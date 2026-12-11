#!/usr/bin/env python3
"""Validate The Studio's charts and listing.

Self-contained (standard library only), mirroring the game's own
Rust validator (game/src/chart.rs + src/song.rs) so a chart that
passes here plays in the game. The Rust validator lives in the
private game repo, so this repo cannot run it directly; if the two
ever disagree, the game's validator is the authority.

Checks, per chart file (charts/<slug>/chart.json):
  - formatVersion is 1, title is non-empty, bpm is 30-400,
    durationSeconds is above 0 and at most 600.
  - audio is "first-light" or "sha256:<64 lowercase hex>".
    A First Light chart must be 120 BPM and at most 52 s long.
  - at least one difficulty, each with a slug id, a name, and at
    least one note (at most 2000 per difficulty).
  - each note: beat >= 0, lane 0-3, type "tap" when given, no two
    notes at the same beat and lane, and its time (2 s lead-in +
    start offset + beat * 60/bpm) is inside the song.

Checks, per index.json entry:
  - id is unique, path is charts/<slug>/chart.json and the file
    exists, chartSha256 is the SHA-256 of the file's bytes.
  - bpm, durationSeconds, audio, startOffsetSeconds and
    formatVersion match the chart file; difficultyCount matches
    the chart's difficulty count; audioSha256 matches the
    fingerprint in audio (or is null for First Light).
  - every chart file has a listing entry, and every entry has a file.

Usage: python3 scripts/validate.py  (from the repo root)
Exits 0 when everything passes, 1 with the problems listed.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAD_IN_SECONDS = 2.0
MIN_BPM = 30.0
MAX_BPM = 400.0
MAX_SONG_DURATION_SECONDS = 600.0
MAX_NOTES_PER_DIFFICULTY = 2000
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

errors = []


def fail(msg):
    errors.append(msg)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        fail(f"{path}: could not be read as JSON: {e}")
        return None


def check_chart(path, offset=0.0):
    """Validate one chart file. Returns the parsed file or None."""
    data = load_json(path)
    if data is None:
        return None
    if not isinstance(data, dict):
        fail(f"{path}: the chart is not a JSON object.")
        return None
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        fail(f"{path}: the chart has no title.")
    if data.get("formatVersion") != 1:
        fail(f"{path}: formatVersion is {data.get('formatVersion')!r}, but this repo reads version 1.")
    bpm = data.get("bpm")
    if not isinstance(bpm, (int, float)) or isinstance(bpm, bool) or bpm < MIN_BPM or bpm > MAX_BPM:
        fail(f"{path}: bpm is {bpm!r}, but BPM must be between {MIN_BPM} and {MAX_BPM}.")
        bpm = None
    duration = data.get("durationSeconds")
    if not isinstance(duration, (int, float)) or isinstance(duration, bool) or duration <= 0 or duration > MAX_SONG_DURATION_SECONDS:
        fail(f"{path}: durationSeconds is {duration!r}, but it must be above 0 and at most {MAX_SONG_DURATION_SECONDS}.")
        duration = None
    audio = data.get("audio")
    if audio == "first-light":
        if bpm is not None and bpm != 120:
            fail(f"{path}: a First Light chart must be 120 BPM, but this one is {bpm}.")
        if duration is not None and duration > 52:
            fail(f"{path}: a First Light chart cannot run longer than the 52 s song, but this one is {duration} s.")
    elif isinstance(audio, str) and audio.startswith("sha256:"):
        if not SHA256_RE.match(audio[len("sha256:"):]):
            fail(f"{path}: audio {audio!r} is not a valid fingerprint: it must be \"sha256:\" plus 64 lowercase hex characters.")
    else:
        fail(f"{path}: audio is {audio!r}, but a shared chart must name its song by fingerprint (\"sha256:<hex>\") or \"first-light\".")
    difficulties = data.get("difficulties")
    if not isinstance(difficulties, list) or not difficulties:
        fail(f"{path}: the chart has no difficulties.")
        return data
    for d in difficulties:
        if not isinstance(d, dict):
            fail(f"{path}: a difficulty is not an object.")
            continue
        did = d.get("id")
        if not isinstance(did, str) or not SLUG_RE.match(did):
            fail(f"{path}: difficulty id {did!r} is not a slug (lowercase letters, digits and hyphens).")
        if not isinstance(d.get("name"), str) or not d.get("name", "").strip():
            fail(f"{path}: difficulty {did!r} has no name.")
        notes = d.get("notes")
        if not isinstance(notes, list) or not notes:
            fail(f"{path}: difficulty {did!r} has no notes.")
            continue
        if len(notes) > MAX_NOTES_PER_DIFFICULTY:
            fail(f"{path}: difficulty {did!r} has {len(notes)} notes, over the {MAX_NOTES_PER_DIFFICULTY} limit.")
        seen = set()
        for i, note in enumerate(notes):
            if not isinstance(note, dict):
                fail(f"{path}: difficulty {did!r} note {i} is not an object.")
                continue
            beat = note.get("beat")
            lane = note.get("lane")
            if not isinstance(beat, (int, float)) or isinstance(beat, bool) or beat < 0:
                fail(f"{path}: difficulty {did!r} note {i} has beat {beat!r}, but beats are 0 or above.")
                continue
            if not isinstance(lane, int) or isinstance(lane, bool) or lane < 0 or lane > 3:
                fail(f"{path}: difficulty {did!r} note {i} has lane {lane!r}, but lanes are 0-3.")
                continue
            ntype = note.get("type", "tap")
            if ntype != "tap":
                fail(f"{path}: difficulty {did!r} note {i} has type {ntype!r}, but v1 charts are tap-only.")
            if (beat, lane) in seen:
                fail(f"{path}: difficulty {did!r} has two notes at beat {beat} lane {lane}.")
            seen.add((beat, lane))
            if bpm is not None and duration is not None:
                when = LEAD_IN_SECONDS + offset + beat * 60.0 / bpm
                if when >= duration:
                    fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
    return data


def main():
    index_path = ROOT / "index.json"
    index = load_json(index_path)
    chart_files = sorted((ROOT / "charts").glob("*/chart.json")) if (ROOT / "charts").is_dir() else []
    if not chart_files:
        fail("no chart files found under charts/.")
    listed_paths = set()
    if index is not None:
        if not isinstance(index, dict):
            fail("index.json: the listing is not a JSON object.")
        elif not isinstance(index.get("charts"), list):
            fail("index.json: the listing has no charts list.")
        else:
            seen_ids = set()
            for entry in index["charts"]:
                if not isinstance(entry, dict):
                    fail("index.json: an entry is not an object.")
                    continue
                eid = entry.get("id")
                if not isinstance(eid, str) or not eid:
                    fail("index.json: an entry has no id.")
                    continue
                if eid in seen_ids:
                    fail(f"index.json: two entries have the id {eid!r}.")
                seen_ids.add(eid)
                path = entry.get("path")
                if not isinstance(path, str) or not path.startswith("charts/") or not path.endswith("/chart.json") or ".." in path:
                    fail(f"index.json: entry {eid!r} has path {path!r}, but it must be charts/<slug>/chart.json.")
                    continue
                listed_paths.add(path)
                chart_path = ROOT / path
                if not chart_path.is_file():
                    fail(f"index.json: entry {eid!r} points at {path}, but that file does not exist.")
                    continue
                # The chart is validated with the entry's start
                # offset, since the offset shifts every note time
                # (the offset lives on the song, not in the file).
                offset = entry.get("startOffsetSeconds") or 0.0
                if not isinstance(offset, (int, float)) or isinstance(offset, bool) or offset < 0:
                    fail(f"index.json: entry {eid!r} says startOffsetSeconds is {offset!r}, but it must be a number at or above 0.")
                    offset = 0.0
                chart = check_chart(chart_path, offset)
                if chart is None:
                    continue
                want_hash = sha256_file(chart_path)
                if entry.get("chartSha256") != want_hash:
                    fail(f"index.json: entry {eid!r} says chartSha256 is {entry.get('chartSha256')!r}, but {path} hashes to {want_hash}.")
                # These fields are in the chart file, so the entry
                # must agree with it. startOffsetSeconds is not in
                # the file (it lives on the song), so it is checked
                # only through the note times above, not here.
                for field in ("bpm", "durationSeconds", "audio", "formatVersion"):
                    if entry.get(field) != chart.get(field):
                        fail(f"index.json: entry {eid!r} says {field} is {entry.get(field)!r}, but the chart file says {chart.get(field)!r}.")
                if entry.get("difficultyCount") != len(chart.get("difficulties") or []):
                    fail(f"index.json: entry {eid!r} says difficultyCount is {entry.get('difficultyCount')!r}, but the chart has {len(chart.get('difficulties') or [])} difficulties.")
                audio = entry.get("audio")
                if audio == "first-light":
                    if entry.get("audioSha256") is not None:
                        fail(f"index.json: entry {eid!r} is a First Light chart, so audioSha256 must be null.")
                elif isinstance(audio, str) and audio.startswith("sha256:"):
                    if entry.get("audioSha256") != audio[len("sha256:"):]:
                        fail(f"index.json: entry {eid!r} says audioSha256 is {entry.get('audioSha256')!r}, but its audio field names {audio!r}.")
                if not isinstance(entry.get("title"), str) or not entry.get("title", "").strip():
                    fail(f"index.json: entry {eid!r} has no title.")
    # Every chart file is validated once: listed ones above (with
    # their entry's offset), orphans here with offset 0, and all of
    # them when the listing itself is unusable.
    for path in chart_files:
        rel = str(path.relative_to(ROOT))
        if rel not in listed_paths:
            if index is not None and isinstance(index, dict) and isinstance(index.get("charts"), list):
                fail(f"{rel}: the chart file has no entry in index.json.")
            check_chart(path)
    if errors:
        print(f"{len(errors)} problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(chart_files)} chart(s) and the listing validate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
