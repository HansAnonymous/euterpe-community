#!/usr/bin/env python3
"""Validate The Studio's charts, themes, songs, and listing.

Self-contained (standard library only), mirroring the game's own
validators (game/src/chart.rs and src/song.rs for charts,
game/theme.js for theme definitions, game/src/music.rs for
created song definitions, game/song-meta.js for song metadata,
game/studio-index.js for the listing summary shape) so
a chart that passes here plays in the game and the listing entry
describes the chart file honestly. The game validators live in
the private game repo, so this repo cannot run them directly; if
the two ever disagree, the game's validators are the authority.

Checks, per chart file (charts/<slug>/chart.json):
  - formatVersion is 1, 2, or 3, title is non-empty, bpm is 30-400,
    durationSeconds is above 0 and at most 600.
  - audio is "first-light", "sha256:<64 lowercase hex>", or
    "created:<64 lowercase hex>" naming a created song
    definition by its canonical hash. A First Light chart
    must be 120 BPM and at most 52 s long. A created song
    chart lists beside its definition (see below), carries
    start offset 0, and matches the definition BPM.
  - genre, when present, is a string that trims to 1-40
    characters. tags, when present, is a list of at most 8
    strings, each trimming to 1-24 characters; tags normalize
    to lowercase, trimmed, and deduped.
  - theme, when present, is an embedded theme definition: an
    object of at most 8192 bytes serialized, known theme fields
    only (top level and palette, so no assets or URLs ride
    along), and a valid definition (format version, id, name,
    author, layout, palette, background effect, character
    fields, semantic colors, conditional song rules, and
    effects level, mirroring game/theme.js). An invalid
    embedded theme fails here even though play would fall
    through to the next look: a submission must not claim a
    look the chart will not wear.
  - themeRef, when present, is a string that trims to 1-128
    characters with no control characters.
  - generated, when present, is the procedural seed record
    (format v2): generator euterpe-procedural-v1, a seed of
    3-32 lowercase letters, digits, and hyphens, mode
    matching the chart, lanes matching a standard chart and
    absent for Taiko, density 5-100, holdChance 0-80 (0 for
    Taiko), and a durationBeats span holding every note of
    the single difficulty.
  - mode, when present, is "standard", "taiko", or
    "taiko-vert" (a format v2 field; Pulse refuses plainly
    until its slice lands).
  - at least one difficulty, each with a slug id, a name, lanes
    3-8 in v2 standard (default 4; v1 is always 4; Taiko
    carries no lanes field, one drum track), and at least one
    note (standard at most 500 per lane: 2000 at 4 lanes, 4000
    at 8; Taiko at most 2000).
  - each standard note: beat >= 0, lane inside the difficulty
    lane count, type "tap" or, in v2, "hold" with
    durationBeats above 0 and its tail inside the song. A tap
    carries no durationBeats. No two notes at the same beat
    and lane, no note head inside a hold body in the same
    lane (a head exactly at the tail is allowed).
  - each Taiko note: beat >= 0 and kind "don" or "ka", with no
    lane, no hold, and no durationBeats. No two notes share a
    beat, whatever their kinds: one track, no chords. A kind
    in a standard chart refuses the other way.
  - every note time (2 s lead-in + start offset + beat *
    60/bpm) is inside the song. Unknown fields are tolerated,
    except v2 fields in a v1 file, which refuse plainly.

Checks, per theme file (themes/<slug>/theme.json):
  - a strict theme definition mirroring validateSharedTheme in
    game/theme.js: at most 8192 bytes serialized, known fields
    only (top level and palette, so no assets or URLs), format
    version 1, slug id of at most 128 characters, name and
    author trimming to 1-128 characters, layout, background
    effect, character fields, semantic colors, conditional
    song rules, effects level, and all ten palette colors.

Checks, per created song file (songs/<slug>/song.json):
  - a strict Music Creator definition mirroring
    game/src/music.rs: format version 1 or 2, known fields
    only at every level, title 1-80 characters, author at
    most 80, genre and tags under the metadata caps, BPM
    30-400, key and scale from the format vocabularies,
    swing 0 to 0.5, 1-12 tracks of known instruments with
    knobs in range, version 1 patternBars and repeats with
    content on the tracks, version 2 named patterns and
    sections with content in the patterns and per-section
    mutes, drum steps or melodic notes matching each
    instrument, note step, degree, and length inside the
    pattern, caps on notes, patterns, sections, bars, and
    total length, and at least one note. Version fields of
    the other version refuse instead of being ignored.
  - the file text is the canonical definition text exactly,
    with no trailing newline: normalized values in format
    order, the same text the game hashes, exports, and
    stores. The hash therefore names the definition itself,
    and a chart naming "created:<hash>" resolves to the
    installed definition in every browser.

Checks, per index.json entry:
  - id is unique, path is charts/<slug>/chart.json and the file
    exists, chartSha256 is the SHA-256 of the file's bytes.
  - bpm, durationSeconds, audio, startOffsetSeconds and
    formatVersion match the chart file; difficultyCount matches
    the chart's difficulty count; audioSha256 matches the
    fingerprint in audio (or is null for First Light).
  - mode, lanes (per difficulty), and holdCount mirror the
    chart file. A v2 entry carries all three exactly; a v1
    entry leaves them out or carries standard, 4 lanes per
    difficulty, and 0 holds. A Taiko entry mirrors lanes as
    one track per difficulty, holdCount 0, and donCount and
    kaCount totals exactly; a standard entry carrying don or
    ka counts refuses.
  - genre and tags mirror the chart file: the same normalized
    values on both sides, or absent on both sides. An entry
    claiming metadata the chart lacks, or a chart carrying
    metadata the entry omits, fails.
  - the theme summary mirrors the chart's song theme. A valid
    embedded theme requires an embedded summary with matching
    name, author, and preview palette (background, surface,
    primary, accent, secondary). A reference alone requires a
    reference summary with a matching ref. Both present
    summarizes as embedded. No song theme means no summary.
    Summary name and author cap at 128 characters; summary
    palette keys stay inside the preview set with hex colors.
  - a created song chart entry carries audioSha256 null,
    startOffsetSeconds 0, songTitle matching the definition
    title, and a song summary (id, title, author,
    definitionSha256, path) mirroring a listed song entry
    whose songSha256 is the hash in the audio field. The
    chart BPM equals the definition BPM and the chart runs
    no longer than the definition. A chart naming a
    definition the listing does not carry fails: installing
    the chart and its song together is the point. A song
    summary on any other chart fails.
  - a song entry (in the songs list, type "song") mirrors
    its definition: title, author, genre and tags present
    exactly when the definition carries them, BPM, key,
    scale, durationSeconds (lead-in and tail included),
    track, pattern, section, bar, and note counts, format
    version, and songSha256 over the file's bytes. Known
    entry fields only.
  - a theme entry (in the themes list, type "theme") mirrors
    its theme file: id, name, title, author, layout, background
    effect and character fields with defaults filled the way
    the file reads, the character summary, the eight-color
    preview palette, effects level present exactly when the
    file carries it, format version, and themeSha256 over the
    file's bytes. Known entry fields only.
  - every chart, theme, and song file has a listing entry,
    and every entry has a file.

Usage: python3 scripts/validate.py  (from the repo root)
Exits 0 when everything passes, 1 with the problems listed.
"""

import hashlib
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEAD_IN_SECONDS = 2.0
MIN_BPM = 30.0
MAX_BPM = 400.0
MAX_SONG_DURATION_SECONDS = 600.0
MAX_NOTES_PER_DIFFICULTY = 2000
MIN_LANES = 3
MAX_LANES = 8
DEFAULT_LANES = 4
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

# Song metadata caps (game/song-meta.js, mirrored in the Rust
# chart validator): one short genre, a short list of short tags.
GENRE_MAX_LENGTH = 40
TAG_MAX_LENGTH = 24
TAGS_MAX_COUNT = 8

# Song theme bounds (game/theme.js): an embedded theme is a full
# theme definition of about a kilobyte; the cap bounds what a
# chart file can carry. A themeRef is a theme id in the gallery
# id space. The listing summary text caps match the game-side
# listing reader (game/studio-index.js).
EMBEDDED_THEME_MAX_BYTES = 8192
THEME_REF_MAX_LENGTH = 128
THEME_SUMMARY_TEXT_MAX = 128

# The fields a theme definition may carry. Embedded themes
# reject anything else, so image assets, URLs, and anything
# executable have no field to hide in: a theme is data, never
# code. Palette fields are the ten named colors, all required.
THEME_FIELDS = {
    "formatVersion", "id", "name", "author", "layout",
    "backgroundEffect", "effectsLevel", "typography", "shape",
    "density", "motion", "semantic", "songRules", "palette",
}
PALETTE_FIELDS = [
    "background", "surface", "surfaceHighlight", "primary",
    "secondary", "accent", "text", "textDim",
    "wgpuAccentA", "wgpuAccentB",
]
THEME_LAYOUTS = ("cards", "pills", "arcade")
BACKGROUND_EFFECTS = ("grid", "orbs", "none")
EFFECTS_LEVELS = ("off", "medium", "max")
CHARACTER_FIELDS = {
    "typography": ("technical", "rounded", "calm"),
    "shape": ("sharp", "soft", "pill"),
    "density": ("compact", "regular", "airy"),
    "motion": ("snappy", "soft", "calm"),
}
SEMANTIC_FIELDS = ("success", "warning", "error")

# Conditional song rules inside a theme definition: conditions
# on song metadata and a partial override. Caps and vocabularies
# mirror game/theme.js.
SONG_RULES_MAX = 12
SONG_RULE_NAME_MAX_LENGTH = 40
SONG_RULE_TAGS_MAX = 8
SONG_RULE_BPM_MIN = 30
SONG_RULE_BPM_MAX = 400
RULE_CONDITION_FIELDS = {"genre", "tags", "bpmMin", "bpmMax", "mode"}
RULE_OVERRIDE_FIELDS = {
    "palette", "backgroundEffect", "effectsLevel",
    "typography", "shape", "density", "motion",
}
RULE_MODES = ("standard", "taiko", "taiko-vert", "panels", "runner", "pulse")

# The listing theme summary: name, author, kind, the reference
# id for a reference, and a preview palette. The preview subset
# the share flow writes is five palette colors; the game-side
# listing reader also tolerates an accent2 key, so the summary
# palette key set includes it, while an embedded summary must
# still match the five-color subset exactly.
THEME_PREVIEW_FIELDS = ["background", "surface", "primary", "accent", "secondary"]
SUMMARY_PALETTE_FIELDS = set(THEME_PREVIEW_FIELDS) | {"accent2"}
SUMMARY_FIELDS = {"name", "author", "kind", "ref", "palette"}

# A shared theme entry (phase 1): the preview palette is the
# eight interface colors, enough for Discover to wear the
# theme tokens before install. Character defaults and labels
# mirror game/theme.js; the summary line joins the four
# labels. Entry fields are known-fields-only, like the theme
# definition itself.
THEME_ENTRY_PREVIEW_FIELDS = [
    "background", "surface", "surfaceHighlight", "primary",
    "accent", "secondary", "text", "textDim",
]
THEME_ENTRY_FIELDS = {
    "type", "id", "name", "title", "author", "description",
    "layout", "backgroundEffect", "typography", "shape",
    "density", "motion", "characterSummary", "palette",
    "effectsLevel", "formatVersion", "path", "themeSha256",
    "submitted",
}
CHARACTER_DEFAULTS = {
    "typography": "calm",
    "shape": "soft",
    "density": "regular",
    "motion": "soft",
}
CHARACTER_LABELS = {
    "typography": {"technical": "Technical", "rounded": "Rounded", "calm": "Calm"},
    "shape": {"sharp": "Sharp", "soft": "Soft", "pill": "Pill"},
    "density": {"compact": "Compact", "regular": "Regular", "airy": "Airy"},
    "motion": {"snappy": "Snappy", "soft": "Soft", "calm": "Calm"},
}
DESCRIPTION_MAX_LENGTH = 1000

# A created song definition (phase 3 slice 3): vocabularies
# and caps mirror game/src/music.rs. The definition is data,
# never audio: installing it renders the song in the game.
SONG_KEYS = (
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B",
)
SONG_SCALES = {
    "major": 7, "minor": 7, "dorian": 7, "pentatonic": 5,
}
DRUM_INSTRUMENTS = ("kick", "snare", "clap", "hat-closed", "hat-open")
MELODIC_INSTRUMENTS = ("bass", "pluck", "pad", "keys")
SONG_FIELDS = {
    "formatVersion", "title", "author", "genre", "tags", "bpm",
    "key", "scale", "swing", "patternBars", "repeats", "tracks",
    "patterns", "sections",
}
SONG_TRACK_FIELDS = {
    "instrument", "volume", "pan", "brightness", "decay",
    "muted", "steps", "notes",
}
SONG_PATTERN_FIELDS = {"name", "bars", "tracks"}
SONG_PATTERN_TRACK_FIELDS = {"steps", "notes"}
SONG_SECTION_FIELDS = {"name", "pattern", "repeats", "mutedTracks"}
SONG_NOTE_FIELDS = {"step", "degree", "length"}
SONG_ENTRY_FIELDS = {
    "type", "id", "title", "author", "description", "genre",
    "tags", "bpm", "key", "scale", "durationSeconds",
    "trackCount", "patternCount", "sectionCount", "bars",
    "noteCount", "formatVersion", "path", "songSha256",
    "submitted",
}
SONG_SUMMARY_FIELDS = {"id", "title", "author", "definitionSha256", "path"}
ENGINE_ENTRY_FIELDS = {
    "type", "id", "title", "author", "description", "baseMode",
    "lanes", "perfectMs", "goodMs", "startLives", "elimination",
    "cutFractionPct", "winCondition", "maxPlayers", "playfields",
    "panelSet", "laneChangeBeats", "jumpBeats", "slideBeats",
    "formatVersion", "path", "engineSha256", "submitted",
}
ENGINE_MAX_BYTES = 16384
MAX_TRACKS = 12
MAX_NOTES_PER_TRACK = 512
MAX_NOTES_TOTAL = 4096
MAX_REPEATS = 64
MAX_PATTERNS = 16
MAX_SECTIONS = 32
MAX_ARRANGEMENT_BARS = 1024
MAX_NAME_CHARS = 40
STEPS_PER_BAR = 16
CREATED_SONG_TAIL_SECONDS = 2.0

# Sentinel for a present field whose shape already failed, so
# mirror comparisons skip it instead of cascading a second
# mismatch error on top of the shape error.
INVALID = object()

errors = []


def fail(msg):
    errors.append(msg)


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path):
    def reject_constant(value):
        # Python's json module accepts NaN and Infinity, which
        # are not JSON and the game's parser refuses them.
        raise ValueError(f"{value} is not valid JSON")

    try:
        return json.loads(path.read_text(), parse_constant=reject_constant)
    except (OSError, ValueError) as e:
        fail(f"{path}: could not be read as JSON: {e}")
        return None


def short_repr(value):
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def quoted_list(values):
    return ", ".join(f'"{value}"' for value in values)


# --- Song metadata: genre and tags ---
# Normalization mirrors game/song-meta.js: genre trims and keeps
# the author's casing, tags trim, lowercase, and dedupe. The
# shape check is stricter than the game's defensive read: a
# present field must be usable as written, because the share
# flow writes usable fields or leaves them out, and a blank or
# over-cap value in a submission is a mistake to name plainly
# rather than metadata to drop quietly.

def normalized_genre(container):
    """The container's genre, None when absent, INVALID when
    present but unusable."""
    if "genre" not in container:
        return None
    value = container["genre"]
    if not isinstance(value, str):
        return INVALID
    genre = value.strip()
    if not genre or len(genre) > GENRE_MAX_LENGTH:
        return INVALID
    return genre


def normalized_tags(container):
    """The container's tags as a normalized list, empty when
    absent, INVALID when present but unusable."""
    if "tags" not in container:
        return []
    value = container["tags"]
    if not isinstance(value, list) or len(value) > TAGS_MAX_COUNT:
        return INVALID
    tags = []
    for raw in value:
        if not isinstance(raw, str):
            return INVALID
        tag = raw.strip().lower()
        if not tag or len(tag) > TAG_MAX_LENGTH:
            return INVALID
        if tag not in tags:
            tags.append(tag)
    return tags


def check_metadata_fields(container, where):
    """Report genre/tags shape problems. `where` names the
    chart file or the listing entry carrying the fields."""
    if "genre" in container:
        value = container["genre"]
        if not isinstance(value, str):
            fail(f"{where}: genre is {short_repr(value)}, but it must be a string of at most {GENRE_MAX_LENGTH} characters.")
        elif not value.strip():
            fail(f"{where}: genre is blank; a genre names the song's genre, or the field stays out.")
        elif len(value.strip()) > GENRE_MAX_LENGTH:
            fail(f"{where}: genre is {len(value.strip())} characters, over the cap of {GENRE_MAX_LENGTH}.")
    if "tags" in container:
        value = container["tags"]
        if not isinstance(value, list):
            fail(f"{where}: tags is {short_repr(value)}, but it must be a list of at most {TAGS_MAX_COUNT} tags.")
        elif len(value) > TAGS_MAX_COUNT:
            fail(f"{where}: tags has {len(value)} entries, over the cap of {TAGS_MAX_COUNT}.")
        else:
            for i, raw in enumerate(value):
                if not isinstance(raw, str):
                    fail(f"{where}: tags[{i}] is {short_repr(raw)}, but each tag must be a string of at most {TAG_MAX_LENGTH} characters.")
                elif not raw.strip():
                    fail(f"{where}: tags[{i}] is blank; a tag is one short label, or the entry stays out of the list.")
                elif len(raw.strip().lower()) > TAG_MAX_LENGTH:
                    fail(f"{where}: the tag {short_repr(raw.strip().lower())} is over {TAG_MAX_LENGTH} characters.")


# --- Song theme: embedded definition and reference ---

def normalized_theme_ref(container):
    """The container's themeRef, None when absent, INVALID when
    present but unusable. Mirrors normalizeThemeRef in
    game/theme.js, with control characters read as the Unicode
    control category, the same set the Rust chart parser drops
    a reference for."""
    if "themeRef" not in container:
        return None
    value = container["themeRef"]
    if not isinstance(value, str):
        return INVALID
    ref = value.strip()
    if (
        not ref
        or len(ref) > THEME_REF_MAX_LENGTH
        or any(unicodedata.category(ch) == "Cc" for ch in ref)
    ):
        return INVALID
    return ref


def check_theme_ref(container, where):
    if "themeRef" not in container:
        return
    value = container["themeRef"]
    if not isinstance(value, str):
        fail(f"{where}: themeRef is {short_repr(value)}, but it must be a theme id string of at most {THEME_REF_MAX_LENGTH} characters.")
    elif not value.strip():
        fail(f"{where}: themeRef is blank; a reference names a theme id, or the field stays out.")
    elif len(value.strip()) > THEME_REF_MAX_LENGTH:
        fail(f"{where}: themeRef is {len(value.strip())} characters, over the cap of {THEME_REF_MAX_LENGTH}.")
    elif any(unicodedata.category(ch) == "Cc" for ch in value.strip()):
        fail(f"{where}: themeRef carries control characters, but a theme id is plain text.")


def song_rule_errors(rule, index):
    """Problems with one conditional song rule, mirroring
    validateSongRule in game/theme.js. A rule with no
    conditions matches every song; an override that sets
    nothing is refused, since it can only be a mistake."""
    at = f"embedded theme songRules[{index}]"
    problems = []
    if not isinstance(rule, dict):
        return [f"{at} is invalid: expected an object with when and apply."]
    for field in rule:
        if field not in ("name", "when", "apply"):
            problems.append(f"{at} is invalid: {field} is not a known rule field.")
    if "name" in rule:
        name = rule["name"]
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name.strip()) > SONG_RULE_NAME_MAX_LENGTH
        ):
            problems.append(
                f"{at} is invalid: name must be a short string of at most "
                f"{SONG_RULE_NAME_MAX_LENGTH} characters."
            )
    when = rule.get("when", {})
    if not isinstance(when, dict):
        problems.append(f"{at} is invalid: when must be an object of conditions.")
        when = {}
    for field in when:
        if field not in RULE_CONDITION_FIELDS:
            problems.append(f"{at} is invalid: when.{field} is not a known condition.")
    if "genre" in when and normalized_genre(when) in (None, INVALID):
        problems.append(f"{at} is invalid: when.genre must be a short genre string.")
    if "tags" in when:
        tags = normalized_tags(when)
        if (
            not isinstance(when["tags"], list)
            or len(when["tags"]) > SONG_RULE_TAGS_MAX
            or tags is INVALID
            or len(tags) != len(when["tags"])
        ):
            problems.append(
                f"{at} is invalid: when.tags must be a list of at most "
                f"{SONG_RULE_TAGS_MAX} short tags."
            )
    for field in ("bpmMin", "bpmMax"):
        if field in when:
            value = when[field]
            if not is_number(value) or value < SONG_RULE_BPM_MIN or value > SONG_RULE_BPM_MAX:
                problems.append(
                    f"{at} is invalid: when.{field} must be a BPM between "
                    f"{SONG_RULE_BPM_MIN} and {SONG_RULE_BPM_MAX}."
                )
    if (
        is_number(when.get("bpmMin"))
        and is_number(when.get("bpmMax"))
        and when["bpmMin"] > when["bpmMax"]
    ):
        problems.append(f"{at} is invalid: when.bpmMin is above when.bpmMax.")
    if "mode" in when and when["mode"] not in RULE_MODES:
        problems.append(
            f"{at} is invalid: when.mode must be {quoted_list(RULE_MODES)}, "
            f"got {short_repr(when['mode'])}."
        )
    apply = rule.get("apply")
    if not isinstance(apply, dict) or not apply:
        problems.append(f"{at} is invalid: apply must set at least one override.")
        return problems
    for field in apply:
        if field not in RULE_OVERRIDE_FIELDS:
            problems.append(f"{at} is invalid: apply.{field} is not a known override.")
    if "palette" in apply:
        palette = apply["palette"]
        if not isinstance(palette, dict) or not palette:
            problems.append(f"{at} is invalid: apply.palette must set at least one color.")
        else:
            for field, value in palette.items():
                if field not in PALETTE_FIELDS:
                    problems.append(
                        f"{at} is invalid: apply.palette.{field} is not a known palette color."
                    )
                elif not isinstance(value, str) or not HEX_COLOR_RE.match(value):
                    problems.append(
                        f"{at} is invalid: apply.palette.{field} must be a hex color "
                        f'like "#4dd0ff", got {short_repr(value)}.'
                    )
    if "backgroundEffect" in apply and apply["backgroundEffect"] not in BACKGROUND_EFFECTS:
        problems.append(
            f"{at} is invalid: apply.backgroundEffect must be "
            f"{quoted_list(BACKGROUND_EFFECTS)}, got {short_repr(apply['backgroundEffect'])}."
        )
    if "effectsLevel" in apply and apply["effectsLevel"] not in EFFECTS_LEVELS:
        problems.append(
            f"{at} is invalid: apply.effectsLevel must be "
            f"{quoted_list(EFFECTS_LEVELS)}, got {short_repr(apply['effectsLevel'])}."
        )
    for field, allowed in CHARACTER_FIELDS.items():
        if field in apply and apply[field] not in allowed:
            problems.append(
                f"{at} is invalid: apply.{field} must be {quoted_list(allowed)}, "
                f"got {short_repr(apply[field])}."
            )
    return problems


def embedded_theme_errors(theme, label="embedded theme"):
    """Problems with an embedded theme definition, mirroring
    validateEmbeddedTheme in game/theme.js: the serialized cap,
    known fields only at the top level and in the palette, then
    the theme definition itself. An empty list means valid."""
    if not isinstance(theme, dict):
        return [
            f"theme is {short_repr(theme)}, but the {label} "
            "must be a theme definition object."
        ]
    problems = []
    try:
        size = len(
            json.dumps(theme, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
    except (TypeError, ValueError, UnicodeEncodeError):
        problems.append(f"{label} is invalid: it cannot be serialized as JSON text.")
    else:
        if size > EMBEDDED_THEME_MAX_BYTES:
            problems.append(
                f"{label} is invalid: it serializes to {size} bytes, "
                f"over the cap of {EMBEDDED_THEME_MAX_BYTES} bytes."
            )
    for field in theme:
        if field not in THEME_FIELDS:
            problems.append(
                f"{label} is invalid: {field} is not a known theme field."
            )
    palette = theme.get("palette")
    if isinstance(palette, dict):
        for field in palette:
            if field not in PALETTE_FIELDS:
                problems.append(
                    f"{label} is invalid: palette.{field} is not a known palette color."
                )
    if theme.get("formatVersion") != 1 or isinstance(theme.get("formatVersion"), bool):
        problems.append(
            f"{label} is invalid: formatVersion must be 1, "
            f"got {short_repr(theme.get('formatVersion'))}."
        )
    for field in ("id", "name", "author"):
        if not isinstance(theme.get(field), str) or not theme.get(field):
            problems.append(
                f"{label} is invalid: {field} must be a non-empty string."
            )
    if theme.get("layout") not in THEME_LAYOUTS:
        problems.append(
            f"{label} is invalid: layout must be {quoted_list(THEME_LAYOUTS)}, "
            f"got {short_repr(theme.get('layout'))}."
        )
    if "backgroundEffect" in theme and theme["backgroundEffect"] not in BACKGROUND_EFFECTS:
        problems.append(
            f"{label} is invalid: backgroundEffect must be "
            f"{quoted_list(BACKGROUND_EFFECTS)}, got {short_repr(theme['backgroundEffect'])}."
        )
    if "effectsLevel" in theme and theme["effectsLevel"] not in EFFECTS_LEVELS:
        problems.append(
            f"{label} is invalid: effectsLevel must be "
            f"{quoted_list(EFFECTS_LEVELS)}, got {short_repr(theme['effectsLevel'])}."
        )
    for field, allowed in CHARACTER_FIELDS.items():
        if field in theme and theme[field] not in allowed:
            problems.append(
                f"{label} is invalid: {field} must be {quoted_list(allowed)}, "
                f"got {short_repr(theme[field])}."
            )
    if "semantic" in theme:
        semantic = theme["semantic"]
        if not isinstance(semantic, dict):
            problems.append(
                f"{label} is invalid: semantic must be an object with "
                "success, warning, and error colors."
            )
        else:
            for field, value in semantic.items():
                if field not in SEMANTIC_FIELDS:
                    problems.append(
                        f"{label} is invalid: semantic.{field} is not a known semantic color."
                    )
                elif not isinstance(value, str) or not HEX_COLOR_RE.match(value):
                    problems.append(
                        f"{label} is invalid: semantic.{field} must be a hex color "
                        f'like "#3ddc84", got {short_repr(value)}.'
                    )
    if "songRules" in theme:
        rules = theme["songRules"]
        if not isinstance(rules, list):
            problems.append(f"{label} is invalid: songRules must be a list of rules.")
        elif len(rules) > SONG_RULES_MAX:
            problems.append(
                f"{label} is invalid: songRules has {len(rules)} rules, "
                f"over the cap of {SONG_RULES_MAX}."
            )
        else:
            for index, rule in enumerate(rules):
                problems.extend(song_rule_errors(rule, index))
    if not isinstance(palette, dict):
        problems.append(
            f"{label} is invalid: palette must be an object with all ten colors."
        )
    else:
        for field in PALETTE_FIELDS:
            value = palette.get(field)
            if not isinstance(value, str) or not HEX_COLOR_RE.match(value):
                problems.append(
                    f"{label} is invalid: palette.{field} must be a hex color "
                    f'like "#4dd0ff", got {short_repr(value)}.'
                )
    return problems


# --- Listing mirrors: genre, tags, and the theme summary ---

def display_value(value):
    return "absent" if value is None else short_repr(value)


def check_theme_summary(entry, chart, where):
    """The entry's theme summary must mirror the chart's song
    theme, the way the share flow writes it from the chart
    (themeSummaryForChart in game/theme.js). Embedded wins when
    both mechanisms are present. When the chart's own theme
    fields already failed their shape checks, the summary check
    stands down so one mistake earns one plain reason."""
    if "theme" in chart:
        if embedded_theme_errors(chart["theme"]):
            return
        expected = "embedded"
    elif "themeRef" in chart:
        if normalized_theme_ref(chart) is INVALID:
            return
        expected = "reference"
    else:
        expected = None
    if expected is None:
        if "theme" in entry:
            fail(
                f"{where} carries a theme summary, but the chart file carries "
                "no song theme; the summary stays out when the chart has none."
            )
        return
    if "theme" not in entry or entry["theme"] is None:
        fail(
            f"{where} has no theme summary, but the chart file carries an "
            f"{expected} song theme; the listing entry mirrors it as a summary."
        )
        return
    summary = entry["theme"]
    if not isinstance(summary, dict):
        fail(
            f"{where} says theme is {short_repr(summary)}, but a theme summary "
            "is an object with name, author, kind, and a preview palette."
        )
        return
    problems = []
    for field in summary:
        if field not in SUMMARY_FIELDS:
            problems.append(f"theme summary field {field} is not a known summary field.")
    if summary.get("kind") != expected:
        problems.append(
            f"theme summary kind is {short_repr(summary.get('kind'))}, but the chart "
            f"file carries an {expected} song theme, so the summary kind is "
            f'"{expected}".'
        )
        for problem in problems:
            fail(f"{where}: {problem}")
        return
    name = summary.get("name")
    name_ok = (
        isinstance(name, str)
        and bool(name.strip())
        and len(name.strip()) <= THEME_SUMMARY_TEXT_MAX
    )
    if not name_ok:
        problems.append(
            "theme summary name must be a non-empty string of at most "
            f"{THEME_SUMMARY_TEXT_MAX} characters."
        )
    author = summary.get("author")
    author_ok = True
    if expected == "embedded" and "author" not in summary:
        author_ok = False
        problems.append("theme summary has no author, but an embedded summary names the theme author.")
    elif "author" in summary and (
        not isinstance(author, str) or len(author.strip()) > THEME_SUMMARY_TEXT_MAX
    ):
        author_ok = False
        problems.append(
            "theme summary author must be a string of at most "
            f"{THEME_SUMMARY_TEXT_MAX} characters."
        )
    palette = summary.get("palette")
    palette_ok = True
    if "palette" in summary:
        if not isinstance(palette, dict):
            palette_ok = False
            problems.append("theme summary palette must be an object of preview colors.")
        else:
            for field, value in palette.items():
                if field not in SUMMARY_PALETTE_FIELDS:
                    palette_ok = False
                    problems.append(
                        f"theme summary palette.{field} is not a preview palette color."
                    )
                elif not isinstance(value, str) or not HEX_COLOR_RE.match(value):
                    palette_ok = False
                    problems.append(
                        f"theme summary palette.{field} must be a hex color "
                        f'like "#4dd0ff", got {short_repr(value)}.'
                    )
            if palette_ok and len(palette) < 2:
                palette_ok = False
                problems.append(
                    "theme summary palette carries fewer than two preview colors; "
                    "a summary strip needs at least two, or the palette stays out."
                )
    if expected == "embedded":
        theme = chart["theme"]
        if "ref" in summary:
            problems.append(
                "theme summary carries a ref, but an embedded summary names the "
                "embedded theme, not a reference."
            )
        if name_ok and name.strip() != theme["name"].strip():
            problems.append(
                f"theme summary name is {short_repr(name.strip())}, but the embedded "
                f"theme in the chart file is named {short_repr(theme['name'].strip())}."
            )
        if author_ok and "author" in summary and author.strip() != theme["author"].strip():
            problems.append(
                f"theme summary author is {short_repr(author.strip())}, but the embedded "
                f"theme in the chart file names author {short_repr(theme['author'].strip())}."
            )
        expected_palette = {
            field: theme["palette"][field].lower() for field in THEME_PREVIEW_FIELDS
        }
        if "palette" not in summary:
            problems.append(
                "theme summary has no palette, but an embedded summary carries the "
                "preview palette subset (background, surface, primary, accent, secondary)."
            )
        elif palette_ok:
            actual_palette = {
                field: value.lower() for field, value in palette.items()
            }
            if actual_palette != expected_palette:
                problems.append(
                    f"theme summary palette is {short_repr(actual_palette)}, but the "
                    f"embedded theme preview palette is {short_repr(expected_palette)}."
                )
    else:
        ref = summary.get("ref")
        chart_ref = normalized_theme_ref(chart)
        if not isinstance(ref, str) or ref.strip() != chart_ref:
            problems.append(
                f"theme summary ref is {short_repr(ref)}, but the chart file "
                f"references theme {short_repr(chart_ref)}."
            )
    for problem in problems:
        fail(f"{where}: {problem}")


def check_entry_mirrors(entry, chart, eid):
    """Genre, tags, and the theme summary in the listing entry
    mirror the chart file, compared in normalized form the same
    way the game normalizes them, so the listing can search,
    filter, and badge without downloading every chart and never
    claims metadata or a look the chart does not carry."""
    where = f"index.json: entry {eid!r}"
    check_metadata_fields(entry, where)
    chart_genre = normalized_genre(chart)
    entry_genre = normalized_genre(entry)
    if chart_genre is not INVALID and entry_genre is not INVALID and chart_genre != entry_genre:
        fail(
            f"{where} says genre is {display_value(entry_genre)}, but the chart "
            f"file says {display_value(chart_genre)}; the listing genre mirrors "
            "the chart genre, or both leave it out."
        )
    chart_tags = normalized_tags(chart)
    entry_tags = normalized_tags(entry)
    if chart_tags is not INVALID and entry_tags is not INVALID and chart_tags != entry_tags:
        fail(
            f"{where} says tags are {short_repr(entry_tags)}, but the chart file "
            f"says {short_repr(chart_tags)}; the listing tags mirror the chart "
            "tags, or both leave them out."
        )
    check_theme_summary(entry, chart, where)
    difficulties = chart.get("difficulties") or []
    chart_mode = chart.get("mode") or "standard"
    taiko = chart_mode in ("taiko", "taiko-vert")
    panel_counts = {"four": 4, "five": 5, "nine": 9}
    def diff_panels(d):
        return isinstance(d, dict) and (
            d.get("playfield") == "panels" or chart_mode == "panels")
    chart_lanes = [
        1 if taiko else (
            panel_counts.get(d.get("panelSet"), 4) if diff_panels(d)
            else (d.get("lanes", DEFAULT_LANES) if isinstance(d, dict) else DEFAULT_LANES))
        for d in difficulties
    ]
    panels_chart = any(diff_panels(d) for d in difficulties)
    def diff_runner(d):
        return isinstance(d, dict) and (
            d.get("playfield") == "runner" or chart_mode == "runner")
    runner_chart = any(diff_runner(d) for d in difficulties)
    def count_kind(kind):
        return sum(
            1 for d in difficulties if isinstance(d, dict)
            for n in (d.get("notes") or [])
            if isinstance(n, dict) and n.get("kind") == kind)
    chart_collect = count_kind("collect")
    chart_obstacles = count_kind("obstacle")
    chart_action_gates = count_kind("action-gate")
    chart_lane_gates = count_kind("lane-gate")
    chart_panel_set = next(
        (d.get("panelSet") for d in difficulties if diff_panels(d)), None) or "four"
    chart_direction = next(
        (d.get("direction") for d in difficulties if diff_panels(d)), None) or "up"
    chart_avoid = sum(
        1 for d in difficulties if isinstance(d, dict)
        for n in (d.get("notes") or [])
        if isinstance(n, dict) and n.get("kind") == "avoid")
    chart_jumps = sum(
        1 for d in difficulties if isinstance(d, dict)
        for n in (d.get("notes") or [])
        if isinstance(n, dict) and n.get("kind") == "jump")
    chart_holds = sum(
        1
        for d in difficulties if isinstance(d, dict)
        for n in (d.get("notes") or [])
        if isinstance(n, dict) and (n.get("type") == "hold" or n.get("kind") == "panel-hold")
    )
    chart_don = sum(
        1
        for d in difficulties if isinstance(d, dict)
        for n in (d.get("notes") or [])
        if isinstance(n, dict) and n.get("kind") == "don"
    )
    chart_ka = sum(
        1
        for d in difficulties if isinstance(d, dict)
        for n in (d.get("notes") or [])
        if isinstance(n, dict) and n.get("kind") == "ka"
    )
    if chart.get("formatVersion") in (2, 3):
        if entry.get("mode") != chart_mode:
            fail(f"{where} says mode is {short_repr(entry.get('mode'))}, but the chart file says {short_repr(chart_mode)}; the listing mode mirrors the chart mode.")
        if entry.get("lanes") != chart_lanes:
            fail(f"{where} says lanes are {short_repr(entry.get('lanes'))}, but the chart file says {short_repr(chart_lanes)}; the listing lanes mirror the chart lane counts.")
        if entry.get("holdCount") != chart_holds:
            fail(f"{where} says holdCount is {short_repr(entry.get('holdCount'))}, but the chart file has {chart_holds} hold(s); the listing holdCount mirrors the chart holds.")
        if taiko:
            if entry.get("donCount") != chart_don:
                fail(f"{where} says donCount is {short_repr(entry.get('donCount'))}, but the chart file has {chart_don} don note(s); the listing donCount mirrors the chart don notes.")
            if entry.get("kaCount") != chart_ka:
                fail(f"{where} says kaCount is {short_repr(entry.get('kaCount'))}, but the chart file has {chart_ka} ka note(s); the listing kaCount mirrors the chart ka notes.")
        elif "donCount" in entry or "kaCount" in entry:
            fail(f"{where} carries donCount or kaCount, but a standard chart has no don or ka notes; those mirrors ride Taiko entries only.")
        if panels_chart:
            for field, value in (("playfield", "panels"),
                    ("panelSet", chart_panel_set),
                    ("direction", chart_direction),
                    ("avoidCount", chart_avoid),
                    ("jumpCount", chart_jumps)):
                if entry.get(field) != value:
                    fail(f"{where} says {field} is {short_repr(entry.get(field))}, but the chart file says {short_repr(value)}; the listing {field} mirrors the chart.")
        elif runner_chart:
            for field, value in (("playfield", "runner"),
                    ("collectCount", chart_collect),
                    ("obstacleCount", chart_obstacles),
                    ("actionGateCount", chart_action_gates),
                    ("laneGateCount", chart_lane_gates)):
                if entry.get(field) != value:
                    fail(f"{where} says {field} is {short_repr(entry.get(field))}, but the chart file says {short_repr(value)}; the listing {field} mirrors the chart.")
            if any(f in entry for f in ("panelSet", "direction", "avoidCount", "jumpCount")):
                fail(f"{where} carries Panels mirrors, but the chart is a Runner chart.")
        elif any(f in entry for f in ("playfield", "panelSet", "direction", "avoidCount", "jumpCount",
                "collectCount", "obstacleCount", "actionGateCount", "laneGateCount")):
            fail(f"{where} carries Layout mirrors, but the chart is not a Panels or Runner chart.")
        if "calculated" in entry:
            bpm = chart.get("bpm")
            duration = chart.get("durationSeconds")
            if is_number(bpm) and is_number(duration):
                expected = max(
                    calculated_difficulty(d, bpm, duration)
                    for d in difficulties if isinstance(d, dict))
                if entry.get("calculated") != expected:
                    fail(f"{where} says calculated is {short_repr(entry.get('calculated'))}, but the chart file calculates {expected}; the listing calculated mirrors the hardest difficulty.")
                if entry.get("calculatorVersion") != CALCULATOR_VERSION:
                    fail(f"{where} says calculatorVersion is {short_repr(entry.get('calculatorVersion'))}, but this repo calculates version {CALCULATOR_VERSION}.")
    else:
        if "mode" in entry and entry.get("mode") != "standard":
            fail(f"{where} says mode is {short_repr(entry.get('mode'))}, but a v1 chart is standard mode.")
        if "lanes" in entry and entry.get("lanes") != chart_lanes:
            fail(f"{where} says lanes are {short_repr(entry.get('lanes'))}, but a v1 chart has 4 lanes per difficulty.")
        if "holdCount" in entry and entry.get("holdCount") != 0:
            fail(f"{where} says holdCount is {short_repr(entry.get('holdCount'))}, but a v1 chart has no holds.")
        if "donCount" in entry or "kaCount" in entry:
            fail(f"{where} carries donCount or kaCount, but a v1 chart is standard mode with no don or ka notes.")



GENERATED_GENERATOR_ID = "euterpe-procedural-v1"
GENERATED_FIELDS = {
    "generator", "seed", "mode", "lanes", "density",
    "holdChance", "durationBeats",
}


def normalize_seed(seed):
    """Seed text in shareable form, mirroring normalize_seed
    in game/src/chart.rs. None when nothing usable remains."""
    if not isinstance(seed, str):
        return None
    out = []
    for char in seed.strip():
        if char in " _-":
            char = "-"
        elif char.isascii() and char.isalnum():
            char = char.lower()
        else:
            return None
        if char == "-" and (not out or out[-1] == "-"):
            continue
        out.append(char)
    while out and out[-1] == "-":
        out.pop()
    text = "".join(out)
    return text if 3 <= len(text) <= 32 else None


def check_generated(data, path, version, mode, taiko, bpm, duration, offset):
    """Bound the generated seed record and cross-check it
    against the chart, mirroring validate_generated in
    game/src/chart.rs. The record must describe this chart:
    same mode, same lanes, notes inside the span, one
    difficulty."""
    if "generated" not in data:
        return
    generated = data["generated"]
    where = f"{path}: generated"
    if version < 2:
        fail(f"{where} is a format v2 field: set formatVersion to 2, or leave generated out.")
    if not isinstance(generated, dict):
        fail(f"{where} must be an object recording the seed and parameters.")
        return
    for field in generated:
        if field not in GENERATED_FIELDS:
            fail(f"{where}.{field} is not a known generated field.")
    if generated.get("generator") != GENERATED_GENERATOR_ID:
        fail(f"{where}.generator is {short_repr(generated.get('generator'))}, but this repo reads {GENERATED_GENERATOR_ID!r}. A seed from another generator would not reproduce this chart.")
    if normalize_seed(generated.get("seed")) is None:
        fail(f"{where}.seed {short_repr(generated.get('seed'))} is not a usable seed: seeds are 3 to 32 lowercase letters, digits, and hyphens, like 'k7p4-9x2m'.")
    if generated.get("mode") != mode:
        fail(f"{where}.mode is {short_repr(generated.get('mode'))}, but the chart mode is {mode!r}. The seed record has to describe this chart.")
    density = generated.get("density")
    if not isinstance(density, int) or isinstance(density, bool) or not 5 <= density <= 100:
        fail(f"{where}.density is {short_repr(density)}; density runs 5 to 100.")
    hold_chance = generated.get("holdChance")
    if not isinstance(hold_chance, int) or isinstance(hold_chance, bool) or not 0 <= hold_chance <= 80:
        fail(f"{where}.holdChance is {short_repr(hold_chance)}; hold chance runs 0 to 80.")
    difficulties = data.get("difficulties")
    difficulties = difficulties if isinstance(difficulties, list) else []
    if taiko:
        if "lanes" in generated:
            fail(f"{where}.lanes is a standard-mode field: a Taiko seed record leaves lanes out.")
        if hold_chance != 0:
            fail(f"{where}.holdChance must be 0 for Taiko: Taiko notes are single don and ka hits.")
    elif mode == "panels":
        lanes = generated.get("lanes")
        if lanes not in (4, 5, 9):
            fail(f"{where}.lanes is {short_repr(lanes)}; a Panels seed record lanes is the panel count, 4, 5, or 9.")
    elif mode == "runner":
        lanes = generated.get("lanes")
        if lanes not in (3, 4, 5):
            fail(f"{where}.lanes is {short_repr(lanes)}; generated.lanes must be 3 to 5 for a runner chart.")
        elif any(
            isinstance(d, dict) and d.get("lanes", DEFAULT_LANES) != lanes
            for d in difficulties
        ):
            fail(f"{where}.lanes is {lanes}, but a difficulty uses a different lane count. The seed record has to describe this chart.")
        if hold_chance != 0:
            fail(f"{where}.holdChance must be 0 for runner: runner notes are collect, obstacle, and gates.")
    else:
        lanes = generated.get("lanes")
        if not isinstance(lanes, int) or isinstance(lanes, bool) or not MIN_LANES <= lanes <= MAX_LANES:
            fail(f"{where}.lanes must be {MIN_LANES} to {MAX_LANES} for a standard chart.")
        elif any(
            isinstance(d, dict) and d.get("lanes", DEFAULT_LANES) != lanes
            for d in difficulties
        ):
            fail(f"{where}.lanes is {lanes}, but a difficulty uses a different lane count. The seed record has to describe this chart.")
    span = generated.get("durationBeats")
    if not is_number(span) or span < 4 or (span * 2) != int(span * 2):
        fail(f"{where}.durationBeats is {short_repr(span)}; the generated span is a whole or half beat count of at least 4.")
        span = None
    if span is not None and bpm is not None and duration is not None:
        span_end = LEAD_IN_SECONDS + offset + span * 60.0 / bpm
        if span_end > duration + 1e-9:
            fail(f"{where}.durationBeats is {span}, ending at {span_end:.2f} s, past the chart length of {duration} s. The generated span has to fit the song.")
    if len(difficulties) != 1:
        fail(f"{where} rides a chart with {len(difficulties)} difficulties; a generated chart has one difficulty.")
    elif span is not None:
        notes = difficulties[0].get("notes") if isinstance(difficulties[0], dict) else None
        for note in notes or []:
            if not isinstance(note, dict) or not is_number(note.get("beat")):
                continue
            end = note["beat"]
            if note.get("type") == "hold" and is_number(note.get("durationBeats")):
                end += note["durationBeats"]
            if note["beat"] >= span or end > span:
                fail(f"{where}.durationBeats is {span}, but a note at beat {note['beat']} runs past it. The seed record has to describe this chart.")
                break


# Tier 2 slice 1 chart fields: sections, captions, tempo
# points, scroll points. Bounds and wording mirror
# game/src/chart.rs validate_v3_fields.
V3_FIELDS = ("sections", "captions", "tempo", "scroll")
MAX_CHART_SECTIONS = 64
SECTION_NAME_MAX = 60
MAX_CAPTIONS = 256
CAPTION_MAX = 120
MAX_TEMPO_POINTS = 128
MAX_SCROLL_POINTS = 256
MAX_RAMP_BEATS = 64
MIN_SCROLL_RATE = 0.25
MAX_SCROLL_RATE = 4.0
CALCULATOR_VERSION = 1


def tempo_pieces(base_bpm, points):
    """Linear BPM pieces (start, end, start_bpm, end_bpm),
    mirroring game/src/timing.rs. A ramp spreads from the
    previous value starting at the point beat."""
    pieces = []
    prev_value = base_bpm
    prev_beat = 0.0
    for point in points or []:
        beat = point.get("beat", 0)
        value = point.get("bpm", base_bpm)
        ramp = point.get("rampBeats", 0) or 0
        if beat > prev_beat:
            pieces.append((prev_beat, beat, prev_value, prev_value))
        if ramp > 0:
            pieces.append((beat, beat + ramp, prev_value, value))
            prev_beat = beat + ramp
        else:
            prev_beat = beat
        prev_value = value
    pieces.append((prev_beat, prev_beat, prev_value, prev_value))
    return pieces


def tempo_beat_seconds(base_bpm, points, beat):
    """Music seconds at a beat under the tempo map."""
    import math
    total = 0.0
    for start, end, va, vb in tempo_pieces(base_bpm, points):
        if beat <= start:
            break
        upto = min(beat, end) if end > start else beat
        if upto <= start:
            continue
        if end == start:
            total += 60.0 * (upto - start) / va
            break
        frac = (upto - start) / (end - start)
        v_upto = va + (vb - va) * frac
        if abs(vb - va) < 1e-12:
            total += 60.0 * (upto - start) / va
        else:
            total += 60.0 * (upto - start) / (v_upto - va) * math.log(v_upto / va) \
                if abs(v_upto - va) > 1e-12 else 60.0 * (upto - start) / va
        if beat <= end:
            break
    else:
        pass
    # Past the last piece the final value holds.
    pieces = tempo_pieces(base_bpm, points)
    last_end = max(end for _, end, _, _ in pieces)
    if beat > last_end:
        # total already integrated to last_end through the
        # zero-length tail piece handling above only when a
        # piece covered it; recompute tail plainly.
        covered = 0.0
        for start, end, va, vb in pieces:
            if end <= start:
                continue
            upto = min(beat, end)
            if upto <= start:
                continue
            frac = (upto - start) / (end - start)
            v_upto = va + (vb - va) * frac
            if abs(v_upto - va) < 1e-12:
                covered += 60.0 * (upto - start) / va
            else:
                covered += 60.0 * (upto - start) / (v_upto - va) * math.log(v_upto / va)
        final = pieces[-1][2]
        return covered + 60.0 * (beat - last_end) / final
    return total


def calculated_difficulty(difficulty, bpm, duration):
    """Mirror of game/src/analysis.rs calculator v1.
    Jump notes expand to both panels and avoid notes sit
    outside the step list, exactly as the game reads it."""
    import math
    raw_notes = [n for n in (difficulty.get("notes") or [])
                 if isinstance(n, dict)]
    if not raw_notes:
        return 1.0
    panel_order = ("left", "down", "up", "right", "center",
                   "up-left", "up-right", "down-left", "down-right")
    notes = []
    avoid_count = 0
    jump_count = 0
    for n in raw_notes:
        kind = n.get("kind")
        if kind == "avoid":
            avoid_count += 1
            continue
        if kind == "jump":
            jump_count += 1
            for panel in n.get("panels") or []:
                lane = (panel_order.index(panel)
                        if panel in panel_order else 0)
                notes.append((n.get("beat", 0), lane, 0))
            continue
        if "lane" in n:
            lane = n["lane"]
        elif n.get("panel") in panel_order:
            lane = panel_order.index(n["panel"])
        elif kind == "ka":
            lane = 1
        else:
            lane = 0
        notes.append((n.get("beat", 0), lane,
                      n.get("durationBeats", 0) or 0))
    notes.sort(key=lambda item: (item[0], item[1]))
    points = difficulty.get("tempo") or []
    times = [tempo_beat_seconds(bpm, points, beat)
             for beat, _lane, _dur in notes]
    peak = 0
    left = 0
    for right, t in enumerate(times):
        while t - times[left] > 4.0:
            left += 1
        peak = max(peak, right - left + 1)
    peak_density = peak / 4.0
    average_density = len(notes) / max(1.0, (duration or 1) - 4.0)
    chord_beats = 0
    i = 0
    while i < len(notes):
        j = i + 1
        while j < len(notes) and notes[j][0] == notes[i][0]:
            j += 1
        if j - i >= 2:
            chord_beats += 1
        i = j
    jacks = 0
    for lane in range(9):
        lane_beats = [beat for beat, here, _d in notes if here == lane]
        for a, b in zip(lane_beats, lane_beats[1:]):
            if b - a <= 0.5 + 1e-9:
                jacks += 1
    hold_coverage = sum(dur for _b, _l, dur in notes)
    distinct = sorted({beat for beat, _l, _d in notes})
    streams = 0
    run = 1
    for a, b in zip(distinct, distinct[1:]):
        if b - a <= 0.5 + 1e-9:
            run += 1
        else:
            if run >= 8:
                streams += 1
            run = 1
    if run >= 8:
        streams += 1
    rates = [1.0] + [p.get("rate", 1)
                     for p in (difficulty.get("scroll") or [])]
    sv_span = max(0.0, math.log2(max(rates) / min(rates)))
    bpms = [p.get("bpm", bpm) for p in points]
    tempo_span = (max(0.0, math.log2(max(bpms) / min(bpms)))
                  if bpms else 0.0)
    total = max(1, len(notes))
    runner_notes = [n for n in raw_notes if n.get("kind") in
                    ("collect", "obstacle", "action-gate", "lane-gate")]
    runner_term = 0.0
    if runner_notes:
        lane_changes = 0
        action_count = 0
        chains = 0
        chain = 0
        lane = None
        for n in sorted(runner_notes, key=lambda x: x.get("beat", 0)):
            kind = n.get("kind")
            if kind in ("collect", "lane-gate"):
                if lane is not None and n.get("lane") is not None and lane != n["lane"]:
                    lane_changes += 1
                lane = n.get("lane")
                if n.get("needs"):
                    action_count += 1
            elif kind == "obstacle":
                chain += 1
                if chain == 3:
                    chains += 1
                if n.get("clearBy") in ("jump", "slide", "any-action"):
                    action_count += 1
            elif kind == "action-gate":
                action_count += 1
            if kind != "obstacle":
                chain = 0
        runner_term = (1.4 * lane_changes / total
                       + 0.9 * action_count / total
                       + 0.4 * min(5, chains))
    value = (
        1.0 + 0.5 * peak_density + 0.35 * average_density
        + 1.5 * chord_beats / total + 1.2 * jacks / total
        + 0.8 * min(1.0, hold_coverage / 32.0)
        + 0.3 * min(5, streams) + 0.8 * min(2.0, sv_span)
        + 0.7 * min(2.0, tempo_span)
        + 1.0 * avoid_count / total + 0.8 * jump_count / total
        + runner_term)
    value = min(20.0, max(1.0, value))
    # Half up, like the game and the JS mirror. Python
    # round() is bankers rounding and lands 0.1 low.
    return math.floor(value * 10 + 0.5) / 10

def check_v3_fields(data, difficulty, path, version, bpm, duration, offset):
    """Validate sections, captions, tempo, scroll of one
    difficulty. Returns (tempo_points, sections)."""
    did = difficulty.get("id")
    where = f"{path}: difficulty {did!r}"
    present = [f for f in V3_FIELDS if difficulty.get(f)]
    if present and version < 3:
        fail(f"{where} carries {present[0]}, a format v3 field: set formatVersion to 3, or leave it out.")
    sections = difficulty.get("sections") or []
    captions = difficulty.get("captions") or []
    tempo = difficulty.get("tempo") or []
    scroll = difficulty.get("scroll") or []
    for field, value in (("sections", sections), ("captions", captions),
                         ("tempo", tempo), ("scroll", scroll)):
        if not isinstance(value, list):
            fail(f"{where} {field} is not a list.")
            return [], []
    audio = data.get("audio")
    synthesized = audio == "first-light" or (
        isinstance(audio, str) and audio.startswith("created:"))
    # Tempo first: section and caption ends read its map.
    if len(tempo) > MAX_TEMPO_POINTS:
        fail(f"{where} has {len(tempo)} tempo points, over the cap of {MAX_TEMPO_POINTS}.")
    prev_beat = None
    prev_ramp_end = 0.0
    for i, point in enumerate(tempo):
        if not isinstance(point, dict):
            fail(f"{where} tempo point {i} is not an object.")
            continue
        beat, point_bpm = point.get("beat"), point.get("bpm")
        ramp = point.get("rampBeats", 0) or 0
        if not is_number(beat) or beat < 0:
            fail(f"{where} tempo point {i} has beat {beat!r}, but beats are 0 or above.")
            continue
        if not is_number(point_bpm) or point_bpm < MIN_BPM or point_bpm > MAX_BPM:
            fail(f"{where} tempo point {i} has bpm {point_bpm!r}, but BPM must be between {MIN_BPM} and {MAX_BPM}.")
        if not is_number(ramp) or ramp < 0 or ramp > MAX_RAMP_BEATS:
            fail(f"{where} tempo point {i} has rampBeats {ramp!r}, but ramps run 0 to {MAX_RAMP_BEATS} beats.")
        if i == 0 and (beat != 0 or point_bpm != bpm or ramp):
            fail(f"{where} first tempo point must sit at beat 0 at the chart BPM {bpm} with no ramp.")
        if prev_beat is not None and beat <= prev_beat:
            fail(f"{where} tempo points must rise in beat; point {i} does not.")
        if beat < prev_ramp_end:
            fail(f"{where} tempo point {i} starts inside the previous ramp.")
        prev_beat = beat
        prev_ramp_end = beat + (ramp if is_number(ramp) else 0)
    if any(is_number(p.get("bpm")) and p.get("bpm") != bpm
           for p in tempo if isinstance(p, dict)) and not synthesized:
        fail(f"{where} changes tempo, but uploaded audio cannot change tempo. Tempo points work on First Light and created songs; scroll velocity carries speed effects on recordings.")
    if len(scroll) > MAX_SCROLL_POINTS:
        fail(f"{where} has {len(scroll)} scroll points, over the cap of {MAX_SCROLL_POINTS}.")
    prev_beat = None
    prev_ramp_end = 0.0
    for i, point in enumerate(scroll):
        if not isinstance(point, dict):
            fail(f"{where} scroll point {i} is not an object.")
            continue
        beat, rate = point.get("beat"), point.get("rate")
        ramp = point.get("rampBeats", 0) or 0
        if not is_number(beat) or beat < 0:
            fail(f"{where} scroll point {i} has beat {beat!r}, but beats are 0 or above.")
            continue
        if not is_number(rate) or rate < MIN_SCROLL_RATE or rate > MAX_SCROLL_RATE:
            fail(f"{where} scroll point {i} has rate {rate!r}, but scroll rate runs {MIN_SCROLL_RATE} to {MAX_SCROLL_RATE}.")
        if not is_number(ramp) or ramp < 0 or ramp > MAX_RAMP_BEATS:
            fail(f"{where} scroll point {i} has rampBeats {ramp!r}, but ramps run 0 to {MAX_RAMP_BEATS} beats.")
        if prev_beat is not None and beat <= prev_beat:
            fail(f"{where} scroll points must rise in beat; point {i} does not.")
        if beat < prev_ramp_end:
            fail(f"{where} scroll point {i} starts inside the previous ramp.")
        prev_beat = beat
        prev_ramp_end = beat + (ramp if is_number(ramp) else 0)

    def beat_time(beat):
        return LEAD_IN_SECONDS + offset + tempo_beat_seconds(bpm, tempo, beat)

    if len(sections) > MAX_CHART_SECTIONS:
        fail(f"{where} has {len(sections)} sections, over the cap of {MAX_CHART_SECTIONS}.")
    ids = set()
    prev_end = None
    for i, section in enumerate(sections):
        if not isinstance(section, dict):
            fail(f"{where} section {i} is not an object.")
            continue
        sid = section.get("id")
        if not isinstance(sid, str) or not SLUG_RE.match(sid):
            fail(f"{where} section {i} id {sid!r} is not a slug (lowercase letters, digits and hyphens).")
        elif sid in ids:
            fail(f"{where} has two sections with id {sid!r}.")
        ids.add(sid)
        name = section.get("name")
        if not isinstance(name, str) or not name.strip() or len(name) > SECTION_NAME_MAX \
                or any(ord(c) < 32 for c in name):
            fail(f"{where} section {sid!r} name must be 1 to {SECTION_NAME_MAX} characters with no control characters.")
        start, end = section.get("startBeat"), section.get("endBeat")
        if not is_number(start) or not is_number(end) or start < 0 or end <= start:
            fail(f"{where} section {sid!r} must run from a start beat to a later end beat.")
            continue
        if prev_end is not None and start < prev_end:
            fail(f"{where} sections overlap or run out of order at {sid!r}.")
        prev_end = end
        phase = section.get("phase", "play")
        if phase not in ("play", "watch", "do", "rest"):
            fail(f"{where} section {sid!r} phase is {phase!r}, but phases are play, watch, do, and rest.")
        card = section.get("card", "none")
        if card not in ("none", "banner", "full"):
            fail(f"{where} section {sid!r} card is {card!r}, but cards are none, banner, and full.")
        if card == "full" and phase not in ("rest", "watch"):
            fail(f"{where} section {sid!r} has a full title card, but full cards sit on rest or watch sections.")
        if duration is not None and bpm is not None and beat_time(end) > duration + 1e-9:
            fail(f"{where} section {sid!r} ends past the chart length.")
    pair_ids = {}
    for section in sections:
        if isinstance(section, dict) and section.get("pairId"):
            pair_ids.setdefault(section["pairId"], []).append(section)
    for section in sections:
        if not isinstance(section, dict):
            continue
        pair = section.get("pairId")
        if pair and section.get("phase", "play") in ("watch", "do"):
            others = [s for s in pair_ids.get(pair, []) if s is not section]
            want = "do" if section.get("phase") == "watch" else "watch"
            if not any(s.get("phase", "play") == want for s in others):
                fail(f"{where} section {section.get('id')!r} pairs by {pair!r} but no {want} section shares it.")
    if len(captions) > MAX_CAPTIONS:
        fail(f"{where} has {len(captions)} captions, over the cap of {MAX_CAPTIONS}.")
    for i, caption in enumerate(captions):
        if not isinstance(caption, dict):
            fail(f"{where} caption {i} is not an object.")
            continue
        text = caption.get("text")
        if not isinstance(text, str) or not text or len(text) > CAPTION_MAX \
                or any(ord(c) < 32 for c in text):
            fail(f"{where} caption {i} text must be 1 to {CAPTION_MAX} characters with no control characters.")
        start, end = caption.get("startBeat"), caption.get("endBeat")
        if not is_number(start) or not is_number(end) or start < 0 or end <= start:
            fail(f"{where} caption {i} must run from a start beat to a later end beat.")
            continue
        if caption.get("place", "below") not in ("below", "above", "center"):
            fail(f"{where} caption {i} place is {caption.get('place')!r}, but places are below, above, and center.")
        if duration is not None and bpm is not None and beat_time(end) > duration + 1e-9:
            fail(f"{where} caption {i} ends past the chart length.")
    return tempo, sections



def check_runner_reachability(data, difficulty, notes, lanes, path):
    """Mirror of the game validator: same-beat notes must
    agree in one avatar state, and the required lane must
    be reachable between judged beats. Impossible beats
    are named."""
    did = difficulty.get("id")
    lane_change = 0.35
    engine = data.get("engine")
    if isinstance(engine, dict) and is_number(engine.get("laneChangeBeats")):
        lane_change = engine["laneChangeBeats"]
    bpm = data.get("bpm") if is_number(data.get("bpm")) else 120
    watch_spans = [
        (sec.get("startBeat"), sec.get("endBeat"))
        for sec in (difficulty.get("sections") or [])
        if isinstance(sec, dict) and sec.get("phase") == "watch"]
    judged = [n for n in notes if isinstance(n, dict)
              and is_number(n.get("beat"))
              and not any(is_number(a) and is_number(b) and a <= n["beat"] < b
                          for a, b in watch_spans)]
    groups = []
    for note in sorted(judged, key=lambda n: n["beat"]):
        if groups and groups[-1][0] == note["beat"]:
            groups[-1][1].append(note)
        else:
            groups.append((note["beat"], [note]))
    def clears(note, lane, vertical):
        kind = note.get("kind")
        if kind == "collect":
            needs = note.get("needs")
            return note.get("lane") == lane and (
                needs is None
                or (needs == "ground" and vertical == 0)
                or (needs == "air" and vertical == 1)
                or (needs == "slide" and vertical == 2))
        if kind == "obstacle":
            if note.get("lane") != lane:
                return True
            clear = note.get("clearBy")
            return ((clear == "jump" and vertical == 1)
                    or (clear == "slide" and vertical == 2)
                    or (clear == "any-action" and vertical != 0))
        if kind == "action-gate":
            return ((note.get("action") == "jump" and vertical == 1)
                    or (note.get("action") == "slide" and vertical == 2))
        if kind == "lane-gate":
            return note.get("lane") == lane
        return False
    possible = [lanes // 2]
    previous = 0.0
    for index, (beat, group) in enumerate(groups):
        here = [lane for lane in range(lanes)
                if any(all(clears(n, lane, v) for n in group)
                       for v in (0, 1, 2))]
        if not here:
            fail(f"{path}: difficulty {did!r} runner beat {beat:g} cannot be satisfied in one avatar state; notes at one beat must agree on lane and action.")
            return
        span = (beat + 2.0 if index == 0 else beat - previous) + 0.12 * bpm / 60.0
        reachable = [lane for lane in here if any(
            lane == start or (abs(lane - start) - 0.5) * lane_change <= span + 1e-9
            for start in possible)]
        if not reachable:
            fail(f"{path}: difficulty {did!r} runner beat {beat:g} is not reachable from the previous judged beat {previous:g}; the lane change needs more time. Move the note later or closer.")
            return
        possible = reachable
        previous = beat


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
    version = data.get("formatVersion")
    if version not in (1, 2, 3) or isinstance(version, bool):
        fail(f"{path}: formatVersion is {version!r}, but this repo reads versions 1, 2, and 3.")
        version = 1
    if version == 1 and "mode" in data:
        fail(f"{path}: mode is a format v2 field: set formatVersion to 2, or leave mode out.")
    mode = data.get("mode", "standard")
    if mode not in ("standard", "taiko", "taiko-vert", "panels", "runner"):
        fail(f"{path}: mode is {mode!r}, but this game plays \"standard\", \"taiko\", \"taiko-vert\", \"panels\", and \"runner\" charts. Pulse mode is not available yet.")
        mode = "standard"
    taiko = mode in ("taiko", "taiko-vert")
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
        has_tempo = any(
            isinstance(d, dict) and d.get("tempo")
            for d in (data.get("difficulties") or []))
        if duration is not None and duration > 52 and not has_tempo:
            fail(f"{path}: a First Light chart cannot run longer than the 52 s song, but this one is {duration} s. A chart with tempo points synthesizes its own length.")
    elif isinstance(audio, str) and audio.startswith("sha256:"):
        if not SHA256_RE.match(audio[len("sha256:"):]):
            fail(f"{path}: audio {audio!r} is not a valid fingerprint: it must be \"sha256:\" plus 64 lowercase hex characters.")
    elif isinstance(audio, str) and audio.startswith("created:"):
        if not SHA256_RE.match(audio[len("created:"):]):
            fail(f"{path}: audio {audio!r} is not a valid created song reference: it must be \"created:\" plus 64 lowercase hex characters, the hash of the canonical song definition.")
    else:
        fail(f"{path}: audio is {audio!r}, but a shared chart must name its song by fingerprint (\"sha256:<hex>\"), by created song definition (\"created:<hex>\"), or \"first-light\".")
    # Song metadata and the song theme: optional fields with
    # absent defaults, checked for shape here and mirrored
    # against the listing entry in check_entry_mirrors. An
    # invalid embedded theme fails a submission even though
    # play would fall through to the next look.
    check_metadata_fields(data, str(path))
    if "theme" in data:
        for problem in embedded_theme_errors(data["theme"]):
            fail(f"{path}: {problem}")
    check_theme_ref(data, str(path))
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
        lanes = d.get("lanes", DEFAULT_LANES)
        if version == 1 and "lanes" in d and lanes != DEFAULT_LANES:
            fail(f"{path}: difficulty {did!r} sets lanes to {lanes!r}, but lane counts are a format v2 field: set formatVersion to 2, or leave lanes out for the v1 4 lanes.")
            lanes = DEFAULT_LANES
        if taiko:
            if lanes != DEFAULT_LANES:
                fail(f"{path}: difficulty {did!r} sets lanes to {lanes!r}, but lanes is a standard-mode field. A {mode} chart has one drum track: leave lanes out.")
            lanes = DEFAULT_LANES
        elif not isinstance(lanes, int) or isinstance(lanes, bool) or lanes < MIN_LANES or lanes > MAX_LANES:
            fail(f"{path}: difficulty {did!r} has lanes {lanes!r}, but standard charts run {MIN_LANES} to {MAX_LANES} lanes.")
            lanes = DEFAULT_LANES
        playfield = d.get("playfield")
        panels = playfield == "panels" or mode == "panels"
        runner = playfield == "runner" or mode == "runner"
        if playfield is not None and playfield not in (
                "lanes", "panels", "runner", "approach", "step-grid",
                "grid-step", "taiko", "taiko-vert"):
            fail(f"{path}: difficulty {did!r} playfield is {playfield!r}; Layout is lanes, panels, runner, approach, step-grid, grid-step, taiko, or taiko-vert.")
        if panels and version < 3:
            fail(f"{path}: difficulty {did!r} is a Panels difficulty, a format v3 field: set formatVersion to 3.")
        if runner and version < 3:
            fail(f"{path}: difficulty {did!r} runner is a format v3 Layout: set formatVersion to 3.")
        if runner and lanes not in (3, 4, 5):
            fail(f"{path}: difficulty {did!r} has lanes {lanes}; runner charts run 3 to 5 lanes.")
        panel_set = d.get("panelSet", "four")
        if panels and panel_set not in ("four", "five", "nine"):
            fail(f"{path}: difficulty {did!r} panelSet is {panel_set!r}; panelSet is four, five, or nine.")
            panel_set = "four"
        if not panels and any(f in d for f in ("panelSet", "direction")):
            fail(f"{path}: difficulty {did!r} carries panelSet or direction, but it is not a Panels difficulty.")
        if panels and d.get("direction", "up") not in ("up", "down"):
            fail(f"{path}: difficulty {did!r} direction is {d.get('direction')!r}; direction is up or down.")
        panel_names = {
            "four": ["left", "down", "up", "right"],
            "five": ["left", "down", "up", "right", "center"],
            "nine": ["left", "down", "up", "right", "center",
                     "up-left", "up-right", "down-left", "down-right"],
        }[panel_set]
        tempo_points, chart_sections = check_v3_fields(
            data, d, path, version, bpm, duration, offset)
        rest_spans = [
            (sec.get("startBeat"), sec.get("endBeat"))
            for sec in chart_sections
            if isinstance(sec, dict) and sec.get("phase") == "rest"]
        notes = d.get("notes")
        if not isinstance(notes, list) or not notes:
            fail(f"{path}: difficulty {did!r} has no notes.")
            continue
        cap = 2000 if panels or runner else MAX_NOTES_PER_DIFFICULTY if version == 1 or taiko else 500 * lanes
        if len(notes) > cap:
            fail(f"{path}: difficulty {did!r} has {len(notes)} notes, over the sanity cap of {cap}.")
        seen = set()
        placed = []
        for i, note in enumerate(notes):
            if not isinstance(note, dict):
                fail(f"{path}: difficulty {did!r} note {i} is not an object.")
                continue
            beat = note.get("beat")
            lane = note.get("lane")
            if not isinstance(beat, (int, float)) or isinstance(beat, bool) or beat < 0:
                fail(f"{path}: difficulty {did!r} note {i} has beat {beat!r}, but beats are 0 or above.")
                continue
            if panels:
                if "lane" in note or "type" in note:
                    fail(f"{path}: difficulty {did!r} note {i} carries lane or type, but a Panels note carries kind and panel.")
                kind = note.get("kind")
                if kind not in ("panel-tap", "panel-hold", "avoid", "jump"):
                    fail(f"{path}: difficulty {did!r} note {i} has kind {kind!r}; Panels notes are panel-tap, panel-hold, avoid, or jump.")
                    continue
                if kind == "jump":
                    targets = note.get("panels")
                    if (not isinstance(targets, list) or len(targets) != 2
                            or targets[0] == targets[1]
                            or any(t not in panel_names for t in targets)):
                        fail(f"{path}: difficulty {did!r} note {i} is a jump without exactly two different panels from the {panel_set} set.")
                        continue
                    if "panel" in note or "durationBeats" in note:
                        fail(f"{path}: difficulty {did!r} note {i} is a jump with panel or durationBeats; a jump carries panels only.")
                    for target in targets:
                        if (beat, target) in seen:
                            fail(f"{path}: difficulty {did!r} has two notes at beat {beat} panel {target}.")
                        seen.add((beat, target))
                        placed.append((target, beat, None, kind))
                else:
                    target = note.get("panel")
                    if target not in panel_names:
                        fail(f"{path}: difficulty {did!r} note {i} panel is {target!r}, not in the {panel_set} set.")
                        continue
                    if "panels" in note:
                        fail(f"{path}: difficulty {did!r} note {i} carries panels; only a jump carries panels.")
                    dur = note.get("durationBeats")
                    if kind == "panel-hold":
                        if not is_number(dur) or dur <= 0:
                            fail(f"{path}: difficulty {did!r} note {i} is a panel-hold without a usable durationBeats.")
                            dur = None
                    elif "durationBeats" in note:
                        fail(f"{path}: difficulty {did!r} note {i} is {kind} with durationBeats; only panel-hold carries a duration.")
                    if (beat, target) in seen:
                        fail(f"{path}: difficulty {did!r} has two notes at beat {beat} panel {target}.")
                    seen.add((beat, target))
                    placed.append((target, beat,
                        dur if kind == "panel-hold" and is_number(dur) else None, kind))
                if any(is_number(a) and is_number(b) and a <= beat < b
                       for a, b in rest_spans):
                    fail(f"{path}: difficulty {did!r} note {i} sits in a rest section; rest sections carry captions, not notes.")
                if bpm is not None and duration is not None:
                    when = LEAD_IN_SECONDS + offset + tempo_beat_seconds(bpm, tempo_points, beat)
                    if when >= duration:
                        fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
                continue
            if runner:
                kind = note.get("kind")
                if kind not in ("collect", "obstacle", "action-gate", "lane-gate"):
                    fail(f"{path}: difficulty {did!r} note {i} has kind {kind!r}; runner notes are collect, obstacle, action-gate, or lane-gate.")
                    continue
                if "panel" in note or "panels" in note:
                    fail(f"{path}: difficulty {did!r} note {i} carries panel or panels, but those are panels fields. A runner note carries lane and kind instead.")
                if "durationBeats" in note or note.get("type", "tap") != "tap":
                    fail(f"{path}: difficulty {did!r} note {i} carries type or durationBeats; a runner note carries kind collect, obstacle, action-gate, or lane-gate.")
                if kind == "action-gate":
                    if any(f in note for f in ("lane", "clearBy", "needs")):
                        fail(f"{path}: difficulty {did!r} note {i} carries lane, clearBy, or needs; an action-gate spans all lanes and carries action only.")
                    if note.get("action") not in ("jump", "slide"):
                        fail(f"{path}: difficulty {did!r} note {i} action is {note.get('action')!r}; an action-gate action is jump or slide.")
                else:
                    if not isinstance(lane, int) or isinstance(lane, bool) or lane < 0 or lane >= lanes:
                        fail(f"{path}: difficulty {did!r} note {i} has lane {lane!r}, but this difficulty has {lanes} lanes, so lanes run 0 to {lanes - 1}.")
                        continue
                    if kind == "collect":
                        if "clearBy" in note or "action" in note:
                            fail(f"{path}: difficulty {did!r} note {i} carries clearBy or action; a collect note carries needs only.")
                        if note.get("needs") not in (None, "ground", "air", "slide"):
                            fail(f"{path}: difficulty {did!r} note {i} needs is {note.get('needs')!r}; needs is ground, air, or slide.")
                    elif kind == "obstacle":
                        if "needs" in note or "action" in note:
                            fail(f"{path}: difficulty {did!r} note {i} carries needs or action; an obstacle note carries clearBy only.")
                        if note.get("clearBy") not in (None, "jump", "slide", "avoid-lane", "any-action"):
                            fail(f"{path}: difficulty {did!r} note {i} clearBy is {note.get('clearBy')!r}; clearBy is jump, slide, avoid-lane, or any-action.")
                    else:
                        if any(f in note for f in ("clearBy", "needs", "action")):
                            fail(f"{path}: difficulty {did!r} note {i} carries clearBy, needs, or action; a lane-gate carries lane only.")
                if any(is_number(a) and is_number(b) and a <= beat < b
                       for a, b in rest_spans):
                    fail(f"{path}: difficulty {did!r} note {i} sits in a rest section; rest sections carry captions, not notes.")
                if bpm is not None and duration is not None:
                    when = LEAD_IN_SECONDS + offset + tempo_beat_seconds(bpm, tempo_points, beat)
                    if when >= duration:
                        fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
                continue
            if taiko:
                if "lane" in note:
                    fail(f"{path}: difficulty {did!r} note {i} has a lane, but lane is a standard-mode field. A {mode} note carries kind \"don\" or \"ka\" instead.")
                kind = note.get("kind")
                if kind not in ("don", "ka"):
                    if "kind" in note:
                        fail(f"{path}: difficulty {did!r} note {i} has kind {kind!r}; Taiko notes are \"don\" or \"ka\".")
                    else:
                        fail(f"{path}: difficulty {did!r} note {i} has no kind; a {mode} note carries kind \"don\" or \"ka\".")
                ntype = note.get("type", "tap")
                if ntype == "hold" or "durationBeats" in note:
                    fail(f"{path}: difficulty {did!r} note {i} is a hold, but holds are a standard-mode note. A {mode} note is a single don or ka hit.")
                elif ntype != "tap":
                    fail(f"{path}: difficulty {did!r} note {i} has type {ntype!r}; a {mode} note carries kind \"don\" or \"ka\" and no type.")
                if beat in seen:
                    fail(f"{path}: difficulty {did!r} has two notes at beat {beat}. A {mode} chart has one drum track, so notes cannot share a beat.")
                seen.add(beat)
                if bpm is not None and duration is not None:
                    when = LEAD_IN_SECONDS + offset + tempo_beat_seconds(bpm, tempo_points, beat)
                    if when >= duration:
                        fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
                continue
            if any(f in note for f in ("clearBy", "needs", "action")):
                fail(f"{path}: difficulty {did!r} note {i} carries clearBy, needs, or action, but those are runner fields. Set playfield to runner, or leave them out.")
            if "kind" in note:
                fail(f"{path}: difficulty {did!r} note {i} has a kind, but kind is a Taiko field. A standard note carries a lane instead.")
            if "lane" not in note:
                fail(f"{path}: difficulty {did!r} note {i} has no lane; a standard note carries lane 0 to {lanes - 1}.")
                continue
            if not isinstance(lane, int) or isinstance(lane, bool) or lane < 0 or lane >= lanes:
                fail(f"{path}: difficulty {did!r} note {i} has lane {lane!r}, but this difficulty has {lanes} lanes, so lanes run 0 to {lanes - 1}.")
                continue
            ntype = note.get("type", "tap")
            duration_beats = note.get("durationBeats")
            if ntype == "tap":
                if "durationBeats" in note:
                    fail(f"{path}: difficulty {did!r} note {i} is a tap with durationBeats; a tap has no duration. Use type \"hold\" for a hold note.")
            elif ntype == "hold":
                if version == 1:
                    fail(f"{path}: difficulty {did!r} note {i} is a hold note; holds are a format v2 feature. Set formatVersion to 2 to use them.")
                if not is_number(duration_beats) or duration_beats <= 0:
                    fail(f"{path}: difficulty {did!r} note {i} is a hold without a usable durationBeats; a hold needs a duration above 0 beats.")
                    duration_beats = None
                elif bpm is not None and duration is not None:
                    end_when = LEAD_IN_SECONDS + offset + tempo_beat_seconds(bpm, tempo_points, beat + duration_beats)
                    if end_when >= duration:
                        fail(f"{path}: difficulty {did!r} note {i} hold ends at beat {beat + duration_beats} ({end_when:.2f} s), past the end of the {duration} s song.")
            else:
                fail(f"{path}: difficulty {did!r} note {i} has type {ntype!r}, but notes are \"tap\" or \"hold\".")
            if any(is_number(a) and is_number(b) and a <= beat < b
                   for a, b in rest_spans):
                fail(f"{path}: difficulty {did!r} note {i} sits in a rest section; rest sections carry captions, not notes.")
            if (beat, lane) in seen:
                fail(f"{path}: difficulty {did!r} has two notes at beat {beat} lane {lane}.")
            seen.add((beat, lane))
            placed.append((lane, beat, duration_beats if ntype == "hold" and is_number(duration_beats) else None, ntype))
            if bpm is not None and duration is not None:
                when = LEAD_IN_SECONDS + offset + tempo_beat_seconds(bpm, tempo_points, beat)
                if when >= duration:
                    fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
        if runner:
            check_runner_reachability(data, d, notes, lanes, path)
        placed.sort(key=lambda item: (str(item[0]), item[1]))
        for (lane_a, beat_a, dur_a, _ka), (lane_b, beat_b, _dur_b, kind_b) in zip(placed, placed[1:]):
            if lane_a == lane_b and dur_a is not None and beat_b < beat_a + dur_a:
                if kind_b == "avoid":
                    fail(f"{path}: difficulty {did!r} has an avoid note at beat {beat_b} on panel {lane_b} inside the hold that runs from beat {beat_a} to {beat_a + dur_a}. An avoid note cannot sit under a hold on the same panel.")
                else:
                    fail(f"{path}: difficulty {did!r} has a note at beat {beat_b} in lane {lane_b} inside the hold that runs from beat {beat_a} to {beat_a + dur_a}. Notes in one lane cannot overlap a hold body.")
    check_generated(data, path, version, mode, taiko, bpm, duration, offset)
    return data



def shared_theme_errors(theme):
    """Problems with a theme shared through The Studio,
    mirroring validateSharedTheme in game/theme.js: the
    strict definition rules, plus the listing caps. The id
    is a slug, because it is the identity charts reference
    and the folder the file lives in."""
    problems = embedded_theme_errors(theme, label="theme")
    if not isinstance(theme, dict):
        return problems
    tid = theme.get("id")
    if isinstance(tid, str) and tid:
        if not SLUG_RE.match(tid) or len(tid) > THEME_SUMMARY_TEXT_MAX:
            problems.append(
                f"theme is invalid: id {short_repr(tid)} must be a slug of "
                "lowercase letters, digits, and hyphens, at most "
                f"{THEME_SUMMARY_TEXT_MAX} characters."
            )
    for field in ("name", "author"):
        value = theme.get(field)
        if isinstance(value, str) and value:
            if not value.strip() or len(value.strip()) > THEME_SUMMARY_TEXT_MAX:
                problems.append(
                    f"theme is invalid: {field} must trim to 1 to "
                    f"{THEME_SUMMARY_TEXT_MAX} characters."
                )
    return problems


def theme_character(theme):
    """Character fields with defaults filled the way
    themeCharacter in game/theme.js reads them."""
    character = {}
    for field, allowed in CHARACTER_FIELDS.items():
        value = theme.get(field) if isinstance(theme, dict) else None
        character[field] = value if value in allowed else CHARACTER_DEFAULTS[field]
    return character


def theme_character_summary(theme):
    character = theme_character(theme)
    return " · ".join(
        CHARACTER_LABELS[field][character[field]]
        for field in ("typography", "shape", "density", "motion")
    )


# --- Created songs: definition validation and canonical text ---
# Mirrors parse_created_song in game/src/music.rs. The game
# validator returns the first problem; this mirror collects
# the problems it can name plainly, and only a definition
# with no problems earns a normalized form, facts, and a
# canonical text to compare the file against.

def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def canonical_float(value):
    """A float the way serde_json writes it in the canonical
    definition: shortest round-trip form, integral values
    keeping their decimal point, exponent without a leading
    zero."""
    text = repr(float(value))
    if "e" in text or "E" in text:
        mantissa, exponent = re.split("[eE]", text)
        exponent = int(exponent)
        if abs(float(value)) >= 1e-5:
            # serde_json writes 0.00001 in decimal form and
            # switches to scientific below that; Python repr
            # switches one step earlier. Shift the shortest
            # digits into decimal form to match.
            sign = "-" if mantissa.startswith("-") else ""
            digits = mantissa.lstrip("-").replace(".", "")
            point = exponent + 1
            if point <= 0:
                text = f"{sign}0.{'0' * (-point)}{digits}"
            elif point >= len(digits):
                text = f"{sign}{digits}{'0' * (point - len(digits))}.0"
            else:
                text = f"{sign}{digits[:point]}.{digits[point:]}"
            return text
        sign = "-" if exponent < 0 else ""
        text = f"{mantissa}e{sign}{abs(exponent)}"
    return text


def canonical_string(value):
    """A string the way serde_json writes it: quotes,
    backslash, and control characters escaped, everything
    else raw UTF-8."""
    out = ['"']
    for ch in value:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\f":
            out.append("\\f")
        elif ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def canonical_json_text(value, depth=0):
    """Pretty JSON in serde_json to_string_pretty shape:
    two-space indent, one entry per line, empty containers
    inline. Dict order is the caller's canonical order."""
    pad = "  " * depth
    inner = "  " * (depth + 1)
    if isinstance(value, dict):
        if not value:
            return "{}"
        parts = [
            f"{inner}{canonical_string(key)}: "
            f"{canonical_json_text(item, depth + 1)}"
            for key, item in value.items()
        ]
        return "{\n" + ",\n".join(parts) + f"\n{pad}" + "}"
    if isinstance(value, list):
        if not value:
            return "[]"
        parts = [
            f"{inner}{canonical_json_text(item, depth + 1)}"
            for item in value
        ]
        return "[\n" + ",\n".join(parts) + f"\n{pad}" + "]"
    if isinstance(value, str):
        return canonical_string(value)
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    if isinstance(value, float):
        return canonical_float(value)
    return str(value)


def created_content_errors(label, instrument, content, bars, max_degree, scale):
    """Problems with one track of note content, plus the
    normalized content and its note count. Drum tracks carry
    steps, melodic tracks carry notes, matching the
    instrument; notes sort into canonical order."""
    problems = []
    steps_total = bars * STEPS_PER_BAR
    if instrument in DRUM_INSTRUMENTS:
        if "notes" in content:
            problems.append(
                f"{label} is a drum track ({instrument}), so it carries steps, not notes.")
        steps = content.get("steps")
        if steps is None:
            if "notes" not in content:
                problems.append(
                    f"{label} is a drum track ({instrument}), so it needs steps.")
            return problems, {}, 0
        if not isinstance(steps, list) or not all(
                isinstance(step, bool) for step in steps):
            problems.append(f"{label} steps must be a list of true and false values.")
            return problems, {}, 0
        if len(steps) != steps_total:
            problems.append(
                f"{label} carries {len(steps)} steps, but a {bars} bar "
                f"pattern carries {steps_total} steps.")
            return problems, {}, 0
        return problems, {"steps": list(steps)}, sum(1 for step in steps if step)
    if "steps" in content:
        problems.append(
            f"{label} is a melodic track ({instrument}), so it carries notes, not steps.")
    notes = content.get("notes")
    if notes is None:
        if "steps" not in content:
            problems.append(
                f"{label} is a melodic track ({instrument}), so it needs notes.")
        return problems, {}, 0
    if not isinstance(notes, list):
        problems.append(f"{label} notes must be a list of note objects.")
        return problems, {}, 0
    if len(notes) > MAX_NOTES_PER_TRACK:
        problems.append(
            f"{label} carries {len(notes)} notes, over the "
            f"{MAX_NOTES_PER_TRACK} note cap per track.")
    normalized = []
    for i, note in enumerate(notes):
        if not isinstance(note, dict):
            problems.append(f"{label} note {i} is not an object.")
            continue
        for field in note:
            if field not in SONG_NOTE_FIELDS:
                problems.append(f"{label} note {i}: {field} is not a known note field.")
        step = note.get("step")
        degree = note.get("degree")
        length = note.get("length", 1)
        if not is_int(step) or step < 0:
            problems.append(f"{label} note {i} step is {short_repr(step)}, but steps are whole numbers from 0.")
            continue
        if not is_int(degree) or degree < 0:
            problems.append(f"{label} note {i} degree is {short_repr(degree)}, but degrees are whole numbers from 0.")
            continue
        if not is_int(length):
            problems.append(f"{label} note lengths run 1 to 64 steps.")
            continue
        normalized.append({"step": step, "degree": degree, "length": length})
    normalized.sort(key=lambda note: (note["step"], note["degree"]))
    previous = None
    for note in normalized:
        if note["step"] >= steps_total:
            problems.append(
                f"{label} has a note at step {note['step']}, past the "
                f"{steps_total} step pattern.")
        if note["degree"] > max_degree:
            problems.append(
                f"{label} has degree {note['degree']}, past the top of the "
                f"{scale} scale grid ({max_degree}).")
        if note["length"] == 0 or note["length"] > 64:
            problems.append(f"{label} note lengths run 1 to 64 steps.")
        elif note["step"] + note["length"] > steps_total:
            problems.append(
                f"{label} has a note running past the end of the pattern: "
                "shorten it or move it earlier.")
        if previous == (note["step"], note["degree"]):
            problems.append(
                f"{label} has two notes at step {note['step']} degree "
                f"{note['degree']}: one note per cell.")
        previous = (note["step"], note["degree"])
    return problems, {"notes": normalized}, len(normalized)


def created_song_definition(data):
    """Validate a created song definition. Returns
    (problems, normalized, facts): normalized is the
    canonical-order definition and facts the listing mirrors,
    both None when problems is non-empty."""
    problems = []
    if not isinstance(data, dict):
        return ["the created song is not a JSON object."], None, None
    for field in data:
        if field not in SONG_FIELDS:
            problems.append(f"{field} is not a known created song field.")
    version = data.get("formatVersion")
    if not is_int(version) or version not in (1, 2):
        problems.append(
            f"created song format version {short_repr(version)} is not "
            "supported: this build reads versions 1 and 2.")
        version = 1
    title = data.get("title")
    title = title.strip() if isinstance(title, str) else ""
    if not title or len(title) > 80:
        problems.append("the created song title must be 1 to 80 characters.")
    author = data.get("author", "")
    author = author.strip() if isinstance(author, str) else None
    if author is None or len(author) > 80:
        problems.append("the created song author must be 80 characters or fewer.")
        author = ""
    genre = None
    if "genre" in data:
        raw_genre = data["genre"]
        if not isinstance(raw_genre, str) or len(raw_genre.strip()) > GENRE_MAX_LENGTH:
            problems.append(
                f"the created song genre must be {GENRE_MAX_LENGTH} characters or fewer.")
        elif raw_genre.strip():
            genre = raw_genre.strip()
    tags = []
    raw_tags = data.get("tags", [])
    if not isinstance(raw_tags, list) or not all(
            isinstance(tag, str) for tag in raw_tags):
        problems.append("created song tags must be a list of strings.")
    else:
        for raw in raw_tags:
            tag = raw.strip().lower()
            if not tag or tag in tags:
                continue
            if len(tag) > TAG_MAX_LENGTH:
                problems.append(
                    f"created song tags must be {TAG_MAX_LENGTH} characters or fewer each.")
                continue
            tags.append(tag)
        if len(tags) > TAGS_MAX_COUNT:
            problems.append(f"a created song carries at most {TAGS_MAX_COUNT} tags.")
    bpm = data.get("bpm")
    if not is_number(bpm) or bpm < MIN_BPM or bpm > MAX_BPM:
        problems.append(
            f"the created song BPM is {short_repr(bpm)}, but BPM must be "
            f"between {MIN_BPM:g} and {MAX_BPM:g}.")
        bpm = None
    key = data.get("key")
    if key not in SONG_KEYS:
        problems.append(
            f"key {short_repr(key)} is not a key: keys run C, C#, D, and so on to B.")
    scale = data.get("scale")
    if scale not in SONG_SCALES:
        problems.append(
            f"scale {short_repr(scale)} is not a scale: scales are "
            f"{', '.join(SONG_SCALES)}.")
        scale = "minor"
    swing = data.get("swing", 0)
    if not is_number(swing) or swing < 0 or swing > 0.5:
        problems.append("swing must be between 0 and 0.5 of a step.")
        swing = 0
    tracks = data.get("tracks")
    if not isinstance(tracks, list) or not tracks or len(tracks) > MAX_TRACKS:
        count = len(tracks) if isinstance(tracks, list) else 0
        problems.append(
            f"a created song carries 1 to {MAX_TRACKS} tracks; "
            f"this one carries {count}.")
        tracks = tracks if isinstance(tracks, list) else []
    instruments = []
    normalized_tracks = []
    for index, track in enumerate(tracks):
        label = f"track {index + 1}"
        if not isinstance(track, dict):
            problems.append(f"{label} is not an object.")
            instruments.append(None)
            normalized_tracks.append({})
            continue
        for field in track:
            if field not in SONG_TRACK_FIELDS:
                problems.append(f"{label}: {field} is not a known track field.")
        instrument = track.get("instrument")
        if instrument not in DRUM_INSTRUMENTS + MELODIC_INSTRUMENTS:
            problems.append(
                f"{label} names instrument {short_repr(instrument)}, which is "
                "not an instrument: instruments are "
                f"{', '.join(DRUM_INSTRUMENTS + MELODIC_INSTRUMENTS)}.")
            instrument = None
        instruments.append(instrument)
        knobs = {}
        for field, default, low, high in (
                ("volume", 80, 0, 100), ("pan", 0, -50, 50),
                ("brightness", 50, 0, 100), ("decay", 50, 0, 100)):
            value = track.get(field, default)
            if not is_int(value) or value < low or value > high:
                if field == "pan":
                    problems.append(f"{label} pan runs -50 to 50.")
                else:
                    problems.append(
                        f"{label} volume, brightness, and decay run 0 to 100.")
                value = default
            knobs[field] = value
        muted = track.get("muted", False)
        if not isinstance(muted, bool):
            problems.append(f"{label} muted must be true or false.")
            muted = False
        normalized = {"instrument": instrument, **knobs}
        if muted:
            normalized["muted"] = True
        normalized_tracks.append(normalized)
    max_degree = SONG_SCALES[scale] * 2
    total_notes = 0
    pattern_bars = None
    repeats = None
    patterns = None
    sections = None
    bars_total = 0
    if version == 1:
        if "patterns" in data or "sections" in data:
            problems.append(
                "format version 1 carries one pattern on its tracks, not "
                "patterns or sections: version 2 carries the arrangement.")
        pattern_bars = data.get("patternBars")
        if not is_int(pattern_bars) or pattern_bars not in (1, 2, 4):
            if pattern_bars is None:
                problems.append(
                    "format version 1 needs patternBars: the pattern length in bars.")
            else:
                problems.append(
                    f"the pattern is {short_repr(pattern_bars)} bars, but a "
                    "pattern is 1, 2, or 4 bars.")
            pattern_bars = 2
        repeats = data.get("repeats")
        if not is_int(repeats) or repeats < 1 or repeats > MAX_REPEATS:
            if repeats is None:
                problems.append(
                    "format version 1 needs repeats: how many times the pattern plays.")
            else:
                problems.append(
                    f"the pattern repeats {short_repr(repeats)} times, but "
                    f"repeats run 1 to {MAX_REPEATS}.")
            repeats = 1
        for index, track in enumerate(tracks):
            if not isinstance(track, dict) or instruments[index] is None:
                continue
            found, content, count = created_content_errors(
                f"track {index + 1}", instruments[index], track,
                pattern_bars, max_degree, scale)
            problems.extend(found)
            normalized_tracks[index].update(content)
            total_notes += count
        bars_total = pattern_bars * repeats
    else:
        if "patternBars" in data or "repeats" in data:
            problems.append(
                "format version 2 sequences patterns as sections, so it "
                "carries no patternBars or repeats.")
        for index, track in enumerate(tracks):
            if isinstance(track, dict) and ("steps" in track or "notes" in track):
                problems.append(
                    f"track {index + 1} carries steps or notes, but version 2 "
                    "keeps note content in the patterns.")
        raw_patterns = data.get("patterns")
        if not isinstance(raw_patterns, list) or not raw_patterns \
                or len(raw_patterns) > MAX_PATTERNS:
            if raw_patterns is None:
                problems.append(
                    "format version 2 needs patterns: the named patterns "
                    "the sections sequence.")
            else:
                count = len(raw_patterns) if isinstance(raw_patterns, list) else 0
                problems.append(
                    f"a created song carries 1 to {MAX_PATTERNS} patterns; "
                    f"this one carries {count}.")
            raw_patterns = raw_patterns if isinstance(raw_patterns, list) else []
        patterns = []
        names = []
        for pattern_index, pattern in enumerate(raw_patterns):
            if not isinstance(pattern, dict):
                problems.append(f"pattern {pattern_index + 1} is not an object.")
                patterns.append({"name": "", "bars": 2, "tracks": []})
                continue
            for field in pattern:
                if field not in SONG_PATTERN_FIELDS:
                    problems.append(
                        f"pattern {pattern_index + 1}: {field} is not a known pattern field.")
            name = pattern.get("name")
            name = name.strip() if isinstance(name, str) else ""
            if not name or len(name) > MAX_NAME_CHARS:
                problems.append(
                    f"pattern {pattern_index + 1} needs a name of 1 to "
                    f"{MAX_NAME_CHARS} characters.")
            folded = name.lower()
            if folded and folded in names:
                problems.append(
                    f'two patterns are named "{name}": pattern names are '
                    "unique, so sections name one pattern.")
            names.append(folded)
            bars = pattern.get("bars")
            if not is_int(bars) or bars not in (1, 2, 4):
                problems.append(
                    f'pattern "{name}" is {short_repr(bars)} bars, but a '
                    "pattern is 1, 2, or 4 bars.")
                bars = 2
            contents = pattern.get("tracks")
            if not isinstance(contents, list) or len(contents) != len(tracks):
                count = len(contents) if isinstance(contents, list) else 0
                problems.append(
                    f'pattern "{name}" carries {count} track entries, but the '
                    f"song carries {len(tracks)} tracks: one entry per track, "
                    "in track order.")
                contents = contents if isinstance(contents, list) else []
            normalized_contents = []
            for track_index, content in enumerate(contents):
                if track_index >= len(instruments) \
                        or instruments[track_index] is None:
                    normalized_contents.append({})
                    continue
                if not isinstance(content, dict):
                    problems.append(
                        f'pattern "{name}" track {track_index + 1} is not an object.')
                    normalized_contents.append({})
                    continue
                for field in content:
                    if field not in SONG_PATTERN_TRACK_FIELDS:
                        problems.append(
                            f'pattern "{name}" track {track_index + 1}: '
                            f"{field} is not a known pattern track field.")
                found, normalized_content, count = created_content_errors(
                    f'pattern "{name}" track {track_index + 1}',
                    instruments[track_index], content, bars,
                    max_degree, scale)
                problems.extend(found)
                normalized_contents.append(normalized_content)
                total_notes += count
            patterns.append(
                {"name": name, "bars": bars, "tracks": normalized_contents})
        raw_sections = data.get("sections")
        if not isinstance(raw_sections, list) or not raw_sections \
                or len(raw_sections) > MAX_SECTIONS:
            if raw_sections is None:
                problems.append(
                    "format version 2 needs sections: the arrangement in play order.")
            else:
                count = len(raw_sections) if isinstance(raw_sections, list) else 0
                problems.append(
                    f"a created song carries 1 to {MAX_SECTIONS} sections; "
                    f"this one carries {count}.")
            raw_sections = raw_sections if isinstance(raw_sections, list) else []
        sections = []
        for index, section in enumerate(raw_sections):
            if not isinstance(section, dict):
                problems.append(f"section {index + 1} is not an object.")
                sections.append(
                    {"name": "", "pattern": 0, "repeats": 1, "mutedTracks": []})
                continue
            for field in section:
                if field not in SONG_SECTION_FIELDS:
                    problems.append(
                        f"section {index + 1}: {field} is not a known section field.")
            name = section.get("name")
            name = name.strip() if isinstance(name, str) else ""
            if not name or len(name) > MAX_NAME_CHARS:
                problems.append(
                    f"section {index + 1} needs a name of 1 to "
                    f"{MAX_NAME_CHARS} characters.")
            pattern_index = section.get("pattern")
            if not is_int(pattern_index) or pattern_index < 0 \
                    or pattern_index >= len(patterns):
                problems.append(
                    f'section "{name}" plays pattern '
                    f"{short_repr(pattern_index)}, but the song carries "
                    f"{len(patterns)} patterns.")
                pattern_index = 0
            section_repeats = section.get("repeats")
            if not is_int(section_repeats) or section_repeats < 1 \
                    or section_repeats > MAX_REPEATS:
                problems.append(
                    f'section "{name}" repeats {short_repr(section_repeats)} '
                    f"times, but repeats run 1 to {MAX_REPEATS}.")
                section_repeats = 1
            muted_tracks = section.get("mutedTracks", [])
            if not isinstance(muted_tracks, list) or not all(
                    is_int(muted) for muted in muted_tracks):
                problems.append(
                    f'section "{name}" mutedTracks must be a list of track numbers.')
                muted_tracks = []
            muted_tracks = sorted(set(muted_tracks))
            for muted in muted_tracks:
                if muted < 0 or muted >= len(tracks):
                    problems.append(
                        f'section "{name}" mutes track {muted + 1}, but the '
                        f"song carries {len(tracks)} tracks.")
            sections.append({
                "name": name, "pattern": pattern_index,
                "repeats": section_repeats, "mutedTracks": muted_tracks,
            })
            if patterns:
                bars_total += patterns[pattern_index]["bars"] * section_repeats
    if total_notes == 0 and not problems:
        problems.append(
            "the created song has no notes: place a step or a note before saving.")
    if total_notes > MAX_NOTES_TOTAL:
        problems.append(
            f"the created song carries {total_notes} notes, over the "
            f"{MAX_NOTES_TOTAL} note cap.")
    if bars_total > MAX_ARRANGEMENT_BARS:
        problems.append(
            f"the arrangement is {bars_total} bars, over the "
            f"{MAX_ARRANGEMENT_BARS} bar limit: fewer repeats or shorter "
            "sections fit it.")
    duration = None
    if bpm is not None:
        duration = LEAD_IN_SECONDS + (bars_total * 4) * 60.0 / bpm \
            + CREATED_SONG_TAIL_SECONDS
        if duration > MAX_SONG_DURATION_SECONDS:
            problems.append(
                f"the created song is {duration:g} seconds long, over the "
                f"{MAX_SONG_DURATION_SECONDS:g} second limit: fewer repeats "
                "or a faster BPM fits it.")
    if problems:
        return problems, None, None
    # A trivial arrangement canonicalizes to version 1, the
    # same collapse the game applies, so a simple loop keeps
    # its slice 1 identity.
    if version == 2 and len(patterns) == 1 and len(sections) == 1 \
            and patterns[0]["name"] == "Pattern 1" \
            and sections[0]["name"] == "Section 1" \
            and sections[0]["pattern"] == 0 \
            and not sections[0]["mutedTracks"]:
        version = 1
        pattern_bars = patterns[0]["bars"]
        repeats = sections[0]["repeats"]
        for track, content in zip(normalized_tracks, patterns[0]["tracks"]):
            track.update(content)
        patterns = None
        sections = None
    normalized = {"formatVersion": version, "title": title, "author": author}
    if genre:
        normalized["genre"] = genre
    if tags:
        normalized["tags"] = tags
    normalized["bpm"] = float(bpm)
    normalized["key"] = key
    normalized["scale"] = scale
    normalized["swing"] = float(swing)
    if version == 1:
        normalized["patternBars"] = pattern_bars
        normalized["repeats"] = repeats
    normalized["tracks"] = normalized_tracks
    if version == 2:
        normalized["patterns"] = patterns
        normalized["sections"] = [
            {field: value for field, value in section.items()
             if field != "mutedTracks" or value}
            for section in sections
        ]
    facts = {
        "title": title, "author": author, "genre": genre, "tags": tags,
        "bpm": bpm, "key": key, "scale": scale,
        "durationSeconds": duration, "trackCount": len(tracks),
        "patternCount": len(patterns) if patterns else 1,
        "sectionCount": len(sections) if sections else 1,
        "bars": bars_total, "noteCount": total_notes,
        "formatVersion": version,
    }
    return [], normalized, facts


def check_song(path):
    """Validate one created song file. Returns (data, facts)
    or (None, None). The file text must be the canonical
    definition text exactly, no trailing newline, so the
    file hash is the definition identity a chart names."""
    data = load_json(path)
    if data is None:
        return None, None
    problems, normalized, facts = created_song_definition(data)
    for problem in problems:
        fail(f"{path}: {problem}")
    if problems:
        return data, None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        fail(f"{path}: could not be read as UTF-8 text: {e}")
        return data, None
    if text != canonical_json_text(normalized):
        fail(
            f"{path}: the song file is not the canonical definition text. "
            "The share flow writes the canonical text exactly, with no "
            "trailing newline, so the file hash names the definition "
            "itself; re-share the song or paste the canonical export.")
        return data, None
    return data, facts


def check_song_entry(entry, facts, eid):
    """A song listing entry mirrors its definition, so
    Discover can render facts and search without downloading
    every definition and never claims a song the file does
    not carry."""
    where = f"index.json: song entry {eid!r}"
    for field in entry:
        if field not in SONG_ENTRY_FIELDS:
            fail(f"{where}: {field} is not a known song entry field.")
    if entry.get("type") != "song":
        fail(f"{where}: type is {short_repr(entry.get('type'))}, but a song entry carries type \"song\".")
    if "description" in entry:
        description = entry["description"]
        if not isinstance(description, str) \
                or len(description.strip()) > DESCRIPTION_MAX_LENGTH:
            fail(f"{where}: description must be a string of at most {DESCRIPTION_MAX_LENGTH} characters.")
    submitted = entry.get("submitted")
    if submitted is not None and (
        not isinstance(submitted, str)
        or not re.match(r"^\d{4}-\d{2}-\d{2}$", submitted)
    ):
        fail(f"{where}: submitted is {short_repr(submitted)}, but it is a date like \"2026-12-23\".")
    if facts is None:
        return
    for field in ("title", "author", "bpm", "key", "scale",
                  "trackCount", "patternCount", "sectionCount",
                  "bars", "noteCount", "formatVersion"):
        if entry.get(field) != facts[field]:
            fail(
                f"{where} says {field} is {short_repr(entry.get(field))}, "
                f"but the song definition says {short_repr(facts[field])}; "
                f"the listing {field} mirrors the definition.")
    duration = entry.get("durationSeconds")
    if not is_number(duration) \
            or abs(duration - facts["durationSeconds"]) > 1e-9:
        fail(
            f"{where} says durationSeconds is {short_repr(duration)}, but "
            f"the song definition runs {facts['durationSeconds']} seconds "
            "with lead-in and tail; the listing duration mirrors the "
            "definition.")
    entry_genre = normalized_genre(entry)
    if entry_genre is not INVALID and entry_genre != facts["genre"]:
        fail(
            f"{where} says genre is {display_value(entry_genre)}, but the "
            f"song definition says {display_value(facts['genre'])}; the "
            "listing genre mirrors the definition, or both leave it out.")
    entry_tags = normalized_tags(entry)
    if entry_tags is not INVALID and entry_tags != facts["tags"]:
        fail(
            f"{where} says tags are {short_repr(entry_tags)}, but the song "
            f"definition says {short_repr(facts['tags'])}; the listing "
            "tags mirror the definition, or both leave them out.")

def check_theme(path):
    """Validate one theme file. Returns the parsed file or None."""
    data = load_json(path)
    if data is None:
        return None
    if not isinstance(data, dict):
        fail(f"{path}: the theme is not a JSON object.")
        return None
    for problem in shared_theme_errors(data):
        fail(f"{path}: {problem}")
    return data


def check_theme_entry(entry, theme, eid):
    """A theme listing entry mirrors its theme file, so
    Discover can preview, search, and badge without
    downloading every theme and never claims a look the
    file does not carry."""
    where = f"index.json: theme entry {eid!r}"
    for field in entry:
        if field not in THEME_ENTRY_FIELDS:
            fail(f"{where}: {field} is not a known theme entry field.")
    if entry.get("type") != "theme":
        fail(f"{where}: type is {short_repr(entry.get('type'))}, but a theme entry carries type \"theme\".")
    if entry.get("id") != theme.get("id"):
        fail(f"{where} says id is {short_repr(entry.get('id'))}, but the theme file says {short_repr(theme.get('id'))}.")
    for field in ("name", "author"):
        want = theme.get(field)
        want = want.strip() if isinstance(want, str) else want
        if entry.get(field) != want:
            fail(f"{where} says {field} is {short_repr(entry.get(field))}, but the theme file says {short_repr(want)}.")
    if entry.get("title") != entry.get("name"):
        fail(f"{where} says title is {short_repr(entry.get('title'))}, but a theme entry title mirrors its name {short_repr(entry.get('name'))}.")
    if "description" in entry:
        description = entry["description"]
        if not isinstance(description, str) or len(description.strip()) > DESCRIPTION_MAX_LENGTH:
            fail(f"{where}: description must be a string of at most {DESCRIPTION_MAX_LENGTH} characters.")
    if entry.get("layout") != theme.get("layout"):
        fail(f"{where} says layout is {short_repr(entry.get('layout'))}, but the theme file says {short_repr(theme.get('layout'))}.")
    want_background = theme.get("backgroundEffect")
    if want_background not in BACKGROUND_EFFECTS:
        want_background = "grid"
    if entry.get("backgroundEffect") != want_background:
        fail(f"{where} says backgroundEffect is {short_repr(entry.get('backgroundEffect'))}, but the theme file reads {short_repr(want_background)}.")
    character = theme_character(theme)
    for field in ("typography", "shape", "density", "motion"):
        if entry.get(field) != character[field]:
            fail(f"{where} says {field} is {short_repr(entry.get(field))}, but the theme file reads {short_repr(character[field])}.")
    want_summary = theme_character_summary(theme)
    if entry.get("characterSummary") != want_summary:
        fail(f"{where} says characterSummary is {short_repr(entry.get('characterSummary'))}, but the theme file reads {short_repr(want_summary)}.")
    palette = entry.get("palette")
    theme_palette = theme.get("palette") if isinstance(theme.get("palette"), dict) else {}
    if not isinstance(palette, dict):
        fail(f"{where}: palette must be an object with the eight preview colors.")
    else:
        for field in palette:
            if field not in THEME_ENTRY_PREVIEW_FIELDS:
                fail(f"{where}: palette.{field} is not a known preview color.")
        for field in THEME_ENTRY_PREVIEW_FIELDS:
            want = theme_palette.get(field)
            want = want.lower() if isinstance(want, str) else want
            got = palette.get(field)
            got = got.lower() if isinstance(got, str) else got
            if got != want:
                fail(f"{where} says palette.{field} is {short_repr(palette.get(field))}, but the theme file says {short_repr(theme_palette.get(field))}.")
    if ("effectsLevel" in theme) != ("effectsLevel" in entry) or (
        "effectsLevel" in theme and entry.get("effectsLevel") != theme.get("effectsLevel")
    ):
        fail(f"{where} says effectsLevel is {short_repr(entry.get('effectsLevel'))}, but the theme file says {short_repr(theme.get('effectsLevel'))}; the entry carries it exactly when the file does.")
    if entry.get("formatVersion") != theme.get("formatVersion"):
        fail(f"{where} says formatVersion is {short_repr(entry.get('formatVersion'))}, but the theme file says {short_repr(theme.get('formatVersion'))}.")
    submitted = entry.get("submitted")
    if submitted is not None and (
        not isinstance(submitted, str)
        or not re.match(r"^\d{4}-\d{2}-\d{2}$", submitted)
    ):
        fail(f"{where}: submitted is {short_repr(submitted)}, but it is a date like \"2026-12-21\".")

def engine_definition(data):
    """Validate an engine definition (tier 1 rules as data).
    Returns (problems, normalized). Bounds mirror
    game/src/engine_def.rs; unknown fields are tolerated so
    later primitives arrive without breaking readers."""
    problems = []
    if not isinstance(data, dict):
        return ["the engine is not a JSON object."], None
    def text(field, maxlen, required=False):
        v = data.get(field)
        if v is None:
            if required: problems.append(f"Engine field {field} is required.")
            return ""
        if not isinstance(v, str):
            problems.append(f"Engine field {field} is text."); return ""
        v = v.strip()
        if required and not v: problems.append(f"Engine field {field} is empty.")
        if len(v) > maxlen:
            problems.append(f"Engine field {field} is at most {maxlen} characters.")
        return v
    def whole(group, field, lo, hi, default):
        v = group.get(field, default)
        if not is_int(v) or v < lo or v > hi:
            problems.append(f"Engine field {field} is a whole number from {lo} to {hi}.")
            return default
        return v
    def group(field):
        v = data.get(field, {})
        if not isinstance(v, dict):
            problems.append(f"Engine field {field} is an object."); return {}
        return v
    format_version = data.get("formatVersion")
    if format_version not in (1, 2) or isinstance(format_version, bool):
        problems.append("Engine formatVersion is 1 or 2.")
        format_version = 1
    v2_fields = ("playfields", "panelSet", "hud", "fail",
                 "sectionFloorPct", "progression", "gradeBy",
                 "laneChangeBeats", "jumpBeats", "slideBeats")
    if format_version == 1 and any(f in data for f in v2_fields):
        problems.append("Engine playfields, panelSet, hud, fail, sectionFloorPct, progression, gradeBy, laneChangeBeats, jumpBeats, and slideBeats are format v2 fields: set formatVersion to 2.")
    eid = text("id", 64, True)
    if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", eid or ""):
        problems.append("Engine id is lowercase letters, digits, and hyphens.")
    base_mode = text("baseMode", 16) or "standard"
    if base_mode not in ("standard", "taiko", "taiko-vert", "panels", "runner"):
        problems.append("Engine baseMode is standard, taiko, taiko-vert, panels, or runner.")
    j, sc, lv, el, combo = (group("judgement"), group("scoring"),
        group("lives"), group("elimination"), group("combo"))
    perfect_ms = whole(j, "perfectMs", 10, 200, 50)
    good_ms = whole(j, "goodMs", 20, 400, 120)
    if perfect_ms >= good_ms:
        problems.append("Engine judgement perfectMs is below goodMs.")
    perfect = whole(sc, "perfect", 1, 10000, 300)
    good = whole(sc, "good", 0, 10000, 100)
    if good > perfect:
        problems.append("Engine scoring good is at most perfect.")
    start = whole(lv, "start", 0, 999, 0)
    enabled = el.get("enabled", start > 0)
    if not isinstance(enabled, bool):
        problems.append("Engine field enabled is true or false."); enabled = False
    if enabled and start == 0:
        problems.append("Engine elimination needs lives start above zero.")
    win = text("winCondition", 16) or ("last-standing" if enabled else "score")
    if win not in ("score", "last-standing", "accuracy"):
        problems.append("Engine winCondition is score, last-standing, or accuracy.")
    if win == "last-standing" and not enabled:
        problems.append("Engine last-standing needs elimination enabled.")
    ghost = text("ghostTap", 16) or "ignore"
    if ghost not in ("ignore", "break-combo", "miss"):
        problems.append("Engine ghostTap is ignore, break-combo, or miss.")
    break_on_miss = combo.get("breakOnMiss", True)
    if not isinstance(break_on_miss, bool):
        problems.append("Engine field breakOnMiss is true or false.")
        break_on_miss = True
    playfields = data.get("playfields")
    if playfields is None:
        playfields = (["panels"] if base_mode == "panels"
                      else ["runner"] if base_mode == "runner"
                      else ["lanes", "taiko", "taiko-vert"])
    allowed_fields = ("lanes", "panels", "runner", "approach",
                      "step-grid", "grid-step", "taiko", "taiko-vert")
    if (not isinstance(playfields, list) or not 1 <= len(playfields) <= 8
            or len(set(playfields)) != len(playfields)
            or any(f not in allowed_fields for f in playfields)):
        problems.append("Engine playfields is 1 to 8 unique Layout names.")
        playfields = ["lanes"]
    panel_set = text("panelSet", 16) or "four"
    if panel_set not in ("four", "five", "nine"):
        problems.append("Engine panelSet is four, five, or nine.")
    hud = data.get("hud")
    if hud is None:
        hud = ["score", "combo", "accuracy"]
    allowed_hud = ("score", "combo", "streak", "lives", "accuracy",
                   "section", "tempo", "progress", "health", "distance")
    if (not isinstance(hud, list) or len(hud) > 6
            or len(set(hud)) != len(hud)
            or any(h not in allowed_hud for h in hud)):
        problems.append("Engine hud is at most 6 unique HUD items.")
        hud = ["score", "combo", "accuracy"]
    fail_rule = text("fail", 16) or ("lives" if start > 0 else "none")
    if fail_rule not in ("none", "lives", "section", "health"):
        problems.append("Engine fail is none, lives, section, or health.")
    progression = text("progression", 16) or "open"
    if progression not in ("open", "gated"):
        problems.append("Engine progression is open or gated.")
    grade_by = text("gradeBy", 16) or "accuracy"
    if grade_by not in ("accuracy", "section", "distance", "survival"):
        problems.append("Engine gradeBy is accuracy, section, distance, or survival.")
    normalized = {
        "formatVersion": format_version, "id": eid, "title": text("title", 80, True),
        "author": text("author", 64), "description": text("description", 400),
        "baseMode": base_mode, "lanes": whole(data, "lanes", 3, 8, 4),
        "judgement": {"perfectMs": perfect_ms, "goodMs": good_ms},
        "scoring": {"perfect": perfect, "good": good},
        "lives": {"start": start,
            "missCost": whole(lv, "missCost", 1, 99, 1),
            "perfectRestore": whole(lv, "perfectRestore", 0, 99, 0),
            "goodRestore": whole(lv, "goodRestore", 0, 99, 0),
            "danger": whole(lv, "danger", 0, 999, 5)},
        "elimination": {"enabled": enabled,
            "cutFractionPct": whole(el, "cutFractionPct", 0, 95, 0),
            "cutMinStanding": whole(el, "cutMinStanding", 2, 16, 3)},
        "winCondition": win,
        "maxPlayers": whole(data, "maxPlayers", 2, 16, 8),
        "ghostTap": ghost, "combo": {"breakOnMiss": break_on_miss},
    }
    if format_version == 2:
        normalized.update({
            "playfields": playfields, "panelSet": panel_set, "hud": hud,
            "fail": fail_rule,
            "sectionFloorPct": whole(data, "sectionFloorPct", 0, 100, 0),
            "progression": progression, "gradeBy": grade_by,
        })
        # Runner timing rides canonical text only when the
        # definition carries it, so existing v2 officials
        # keep their hashes.
        for field, lo, hi in (("laneChangeBeats", 0.1, 1),
                              ("jumpBeats", 0.25, 2),
                              ("slideBeats", 0.25, 2)):
            if field in data:
                value = data[field]
                if not is_number(value) or value < lo or value > hi:
                    problems.append(
                        f"Engine field {field} is a number from {lo:g} to {hi:g}.")
                else:
                    normalized[field] = value
    return problems, (normalized if not problems else None)


def check_engine(path):
    """Validate one engine file. The file text must be the
    canonical definition text exactly, so the file hash is
    the definition identity rooms exchange."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        fail(f"{path}: could not be read as UTF-8 text: {e}")
        return None
    if len(text.encode("utf-8")) > ENGINE_MAX_BYTES:
        fail(f"{path}: Engine definition is at most {ENGINE_MAX_BYTES} bytes.")
        return None
    data = load_json(path)
    if data is None:
        return None
    problems, normalized = engine_definition(data)
    for problem in problems:
        fail(f"{path}: {problem}")
    if normalized is None:
        return None
    if text != json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False):
        fail(f"{path}: the engine file is not the canonical definition text. "
             "The share flow writes the canonical text exactly, with no "
             "trailing newline, so the file hash names the definition itself.")
        return None
    return normalized


def check_engine_entry(entry, defn, eid):
    where = f"index.json: engine entry {eid!r}"
    for field in entry:
        if field not in ENGINE_ENTRY_FIELDS:
            fail(f"{where}: {field} is not a known engine entry field.")
    if entry.get("type") != "engine":
        fail(f"{where}: type is {short_repr(entry.get('type'))}, but an engine entry carries type \"engine\".")
    if defn is None:
        return
    want = {
        "id": defn["id"], "title": defn["title"], "author": defn["author"],
        "baseMode": defn["baseMode"], "lanes": defn["lanes"],
        "perfectMs": defn["judgement"]["perfectMs"],
        "goodMs": defn["judgement"]["goodMs"],
        "startLives": defn["lives"]["start"],
        "elimination": defn["elimination"]["enabled"],
        "cutFractionPct": defn["elimination"]["cutFractionPct"],
        "winCondition": defn["winCondition"],
        "maxPlayers": defn["maxPlayers"], "formatVersion": defn["formatVersion"],
    }
    if defn["formatVersion"] == 2:
        want["playfields"] = defn["playfields"]
        want["panelSet"] = defn["panelSet"]
        for field in ("laneChangeBeats", "jumpBeats", "slideBeats"):
            if field in defn:
                want[field] = defn[field]
    for field, value in want.items():
        if entry.get(field) != value:
            fail(f"{where} says {field} is {short_repr(entry.get(field))}, "
                 f"but the engine definition says {short_repr(value)}; "
                 "the listing mirrors the definition.")

def main():
    # Problem messages quote submitted values; a value with
    # characters the terminal encoding cannot carry must not
    # crash the report itself.
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):
        pass
    index_path = ROOT / "index.json"
    index = load_json(index_path)
    chart_files = sorted((ROOT / "charts").glob("*/chart.json")) if (ROOT / "charts").is_dir() else []
    theme_files = sorted((ROOT / "themes").glob("*/theme.json")) if (ROOT / "themes").is_dir() else []
    song_files = sorted((ROOT / "songs").glob("*/song.json")) if (ROOT / "songs").is_dir() else []
    engine_files = sorted((ROOT / "engines").glob("*/engine.json")) if (ROOT / "engines").is_dir() else []
    if not chart_files and not theme_files and not song_files and not engine_files:
        fail("no chart files found under charts/, no theme files under themes/, no song files under songs/, and no engine files under engines/.")
    listed_paths = set()
    listed_theme_paths = set()
    listed_song_paths = set()
    listed_engine_paths = set()
    # Listed created songs by definition hash, for the chart
    # cross-check: a created song chart lists beside its
    # definition, so a player installs both and plays.
    listed_songs_by_hash = {}
    if index is not None:
        if not isinstance(index, dict):
            fail("index.json: the listing is not a JSON object.")
        elif not isinstance(index.get("charts"), list):
            fail("index.json: the listing has no charts list.")
        else:
            songs = index.get("songs", [])
            if not isinstance(songs, list):
                fail("index.json: the listing songs list is not a list.")
                songs = []
            seen_song_ids = set()
            for entry in songs:
                if not isinstance(entry, dict):
                    fail("index.json: a song entry is not an object.")
                    continue
                eid = entry.get("id")
                if not isinstance(eid, str) or not eid:
                    fail("index.json: a song entry has no id.")
                    continue
                if eid in seen_song_ids:
                    fail(f"index.json: two song entries have the id {eid!r}.")
                seen_song_ids.add(eid)
                path = entry.get("path")
                if path != f"songs/{eid}/song.json":
                    fail(f"index.json: song entry {eid!r} has path {short_repr(path)}, but it must be songs/{eid}/song.json.")
                    continue
                listed_song_paths.add(path)
                song_path = ROOT / path
                if not song_path.is_file():
                    fail(f"index.json: song entry {eid!r} points at {path}, but that file does not exist.")
                    continue
                _song, facts = check_song(song_path)
                want_hash = sha256_file(song_path)
                if entry.get("songSha256") != want_hash:
                    fail(f"index.json: song entry {eid!r} says songSha256 is {entry.get('songSha256')!r}, but {path} hashes to {want_hash}.")
                check_song_entry(entry, facts, eid)
                if isinstance(entry.get("songSha256"), str):
                    listed_songs_by_hash[entry["songSha256"]] = (entry, facts)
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
                if isinstance(audio, str) and audio.startswith("created:"):
                    definition_hash = audio[len("created:"):]
                    if entry.get("audioSha256") is not None:
                        fail(f"index.json: entry {eid!r} is a created song chart, so audioSha256 must be null: the definition hash names the song.")
                    if (entry.get("startOffsetSeconds") or 0) != 0:
                        fail(f"index.json: entry {eid!r} says startOffsetSeconds is {entry.get('startOffsetSeconds')!r}, but a created song chart carries offset 0: the definition is the tempo map.")
                    listed = listed_songs_by_hash.get(definition_hash)
                    if listed is None:
                        fail(f"index.json: entry {eid!r} plays on the created song {audio!r}, but the listing carries no song entry with that definition hash; the definition lists beside the chart, so a player installs both and plays.")
                    else:
                        song_entry, song_facts = listed
                        summary = entry.get("song")
                        if not isinstance(summary, dict):
                            fail(f"index.json: entry {eid!r} has no song summary, but a created song chart entry mirrors its listed definition as a summary (id, title, author, definitionSha256, path).")
                        else:
                            for field in summary:
                                if field not in SONG_SUMMARY_FIELDS:
                                    fail(f"index.json: entry {eid!r}: song summary field {field} is not a known summary field.")
                            want_summary = {
                                "id": song_entry.get("id"),
                                "title": song_entry.get("title"),
                                "author": song_entry.get("author") or "",
                                "definitionSha256": definition_hash,
                                "path": song_entry.get("path"),
                            }
                            for field, want in want_summary.items():
                                if summary.get(field) != want:
                                    fail(f"index.json: entry {eid!r} says song summary {field} is {short_repr(summary.get(field))}, but the listed song entry says {short_repr(want)}; the summary mirrors the listed definition.")
                        if entry.get("songTitle") != song_entry.get("title"):
                            fail(f"index.json: entry {eid!r} says songTitle is {short_repr(entry.get('songTitle'))}, but the listed song is titled {short_repr(song_entry.get('title'))}.")
                        if song_facts is not None:
                            if entry.get("bpm") != song_facts["bpm"]:
                                fail(f"index.json: entry {eid!r} says bpm is {entry.get('bpm')!r}, but the song definition runs at {song_facts['bpm']!r} BPM; a created song chart matches its definition exactly.")
                            chart_duration = entry.get("durationSeconds")
                            if is_number(chart_duration) and chart_duration > song_facts["durationSeconds"] + 1e-9:
                                fail(f"index.json: entry {eid!r} runs {chart_duration!r} seconds, longer than its created song at {song_facts['durationSeconds']} seconds.")
                elif "song" in entry:
                    fail(f"index.json: entry {eid!r} carries a song summary, but its audio is not a created song definition; the summary rides created song charts only.")
                # Genre, tags, and the theme summary mirror the
                # chart file in normalized form.
                check_entry_mirrors(entry, chart, eid)
                if not isinstance(entry.get("title"), str) or not entry.get("title", "").strip():
                    fail(f"index.json: entry {eid!r} has no title.")
            themes = index.get("themes", [])
            if not isinstance(themes, list):
                fail("index.json: the listing themes list is not a list.")
                themes = []
            seen_theme_ids = set()
            for entry in themes:
                if not isinstance(entry, dict):
                    fail("index.json: a theme entry is not an object.")
                    continue
                eid = entry.get("id")
                if not isinstance(eid, str) or not eid:
                    fail("index.json: a theme entry has no id.")
                    continue
                if eid in seen_theme_ids:
                    fail(f"index.json: two theme entries have the id {eid!r}.")
                seen_theme_ids.add(eid)
                path = entry.get("path")
                if path != f"themes/{eid}/theme.json":
                    fail(f"index.json: theme entry {eid!r} has path {short_repr(path)}, but it must be themes/{eid}/theme.json.")
                    continue
                listed_theme_paths.add(path)
                theme_path = ROOT / path
                if not theme_path.is_file():
                    fail(f"index.json: theme entry {eid!r} points at {path}, but that file does not exist.")
                    continue
                theme = check_theme(theme_path)
                if theme is None:
                    continue
                want_hash = sha256_file(theme_path)
                if entry.get("themeSha256") != want_hash:
                    fail(f"index.json: theme entry {eid!r} says themeSha256 is {entry.get('themeSha256')!r}, but {path} hashes to {want_hash}.")
                check_theme_entry(entry, theme, eid)
            engines = index.get("engines", [])
            if not isinstance(engines, list):
                fail("index.json: the listing engines list is not a list.")
                engines = []
            seen_engine_ids = set()
            for entry in engines:
                if not isinstance(entry, dict):
                    fail("index.json: an engine entry is not an object.")
                    continue
                eid = entry.get("id")
                if not isinstance(eid, str) or not eid:
                    fail("index.json: an engine entry has no id.")
                    continue
                if eid in seen_engine_ids:
                    fail(f"index.json: two engine entries have the id {eid!r}.")
                seen_engine_ids.add(eid)
                path = entry.get("path")
                if path != f"engines/{eid}/engine.json":
                    fail(f"index.json: engine entry {eid!r} has path {short_repr(path)}, but it must be engines/{eid}/engine.json.")
                    continue
                listed_engine_paths.add(path)
                engine_path = ROOT / path
                if not engine_path.is_file():
                    fail(f"index.json: engine entry {eid!r} points at {path}, but that file does not exist.")
                    continue
                defn = check_engine(engine_path)
                want_hash = sha256_file(engine_path)
                if entry.get("engineSha256") != want_hash:
                    fail(f"index.json: engine entry {eid!r} says engineSha256 is {entry.get('engineSha256')!r}, but {path} hashes to {want_hash}.")
                check_engine_entry(entry, defn, eid)
    # Every chart file is validated once: listed ones above (with
    # their entry's offset), orphans here with offset 0, and all of
    # them when the listing itself is unusable.
    for path in chart_files:
        rel = str(path.relative_to(ROOT))
        if rel not in listed_paths:
            if index is not None and isinstance(index, dict) and isinstance(index.get("charts"), list):
                fail(f"{rel}: the chart file has no entry in index.json.")
            check_chart(path)
    for path in theme_files:
        rel = str(path.relative_to(ROOT))
        if rel not in listed_theme_paths:
            if index is not None and isinstance(index, dict) and isinstance(index.get("charts"), list):
                fail(f"{rel}: the theme file has no entry in index.json.")
            check_theme(path)
    for path in engine_files:
        rel = str(path.relative_to(ROOT))
        if rel not in listed_engine_paths:
            if index is not None and isinstance(index, dict) and isinstance(index.get("charts"), list):
                fail(f"{rel}: the engine file has no entry in index.json.")
            check_engine(path)
    for path in song_files:
        rel = str(path.relative_to(ROOT))
        if rel not in listed_song_paths:
            if index is not None and isinstance(index, dict) and isinstance(index.get("charts"), list):
                fail(f"{rel}: the song file has no entry in index.json.")
            check_song(path)
    if errors:
        print(f"{len(errors)} problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(chart_files)} chart(s), {len(theme_files)} theme(s), {len(song_files)} song(s), {len(engine_files)} engine(s), and the listing validate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
