#!/usr/bin/env python3
"""Validate The Studio's charts, themes, and listing.

Self-contained (standard library only), mirroring the game's own
validators (game/src/chart.rs and src/song.rs for charts,
game/theme.js for theme definitions, game/song-meta.js for song
metadata, game/studio-index.js for the listing summary shape) so
a chart that passes here plays in the game and the listing entry
describes the chart file honestly. The game validators live in
the private game repo, so this repo cannot run them directly; if
the two ever disagree, the game's validators are the authority.

Checks, per chart file (charts/<slug>/chart.json):
  - formatVersion is 1 or 2, title is non-empty, bpm is 30-400,
    durationSeconds is above 0 and at most 600.
  - audio is "first-light" or "sha256:<64 lowercase hex>".
    A First Light chart must be 120 BPM and at most 52 s long.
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
  - a theme entry (in the themes list, type "theme") mirrors
    its theme file: id, name, title, author, layout, background
    effect and character fields with defaults filled the way
    the file reads, the character summary, the eight-color
    preview palette, effects level present exactly when the
    file carries it, format version, and themeSha256 over the
    file's bytes. Known entry fields only.
  - every chart and theme file has a listing entry, and every
    entry has a file.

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
RULE_MODES = ("standard", "taiko", "taiko-vert", "pulse")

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
    chart_lanes = [
        1 if taiko else (d.get("lanes", DEFAULT_LANES) if isinstance(d, dict) else DEFAULT_LANES)
        for d in difficulties
    ]
    chart_holds = sum(
        1
        for d in difficulties if isinstance(d, dict)
        for n in (d.get("notes") or [])
        if isinstance(n, dict) and n.get("type") == "hold"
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
    if chart.get("formatVersion") == 2:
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
    if version != 2:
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
    if version not in (1, 2) or isinstance(version, bool):
        fail(f"{path}: formatVersion is {version!r}, but this repo reads versions 1 and 2.")
        version = 1
    if version == 1 and "mode" in data:
        fail(f"{path}: mode is a format v2 field: set formatVersion to 2, or leave mode out.")
    mode = data.get("mode", "standard")
    if mode not in ("standard", "taiko", "taiko-vert"):
        fail(f"{path}: mode is {mode!r}, but this game plays \"standard\", \"taiko\", and \"taiko-vert\" charts. Pulse mode is not available yet.")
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
        if duration is not None and duration > 52:
            fail(f"{path}: a First Light chart cannot run longer than the 52 s song, but this one is {duration} s.")
    elif isinstance(audio, str) and audio.startswith("sha256:"):
        if not SHA256_RE.match(audio[len("sha256:"):]):
            fail(f"{path}: audio {audio!r} is not a valid fingerprint: it must be \"sha256:\" plus 64 lowercase hex characters.")
    else:
        fail(f"{path}: audio is {audio!r}, but a shared chart must name its song by fingerprint (\"sha256:<hex>\") or \"first-light\".")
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
        notes = d.get("notes")
        if not isinstance(notes, list) or not notes:
            fail(f"{path}: difficulty {did!r} has no notes.")
            continue
        cap = MAX_NOTES_PER_DIFFICULTY if version == 1 or taiko else 500 * lanes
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
                    when = LEAD_IN_SECONDS + offset + beat * 60.0 / bpm
                    if when >= duration:
                        fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
                continue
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
                    end_when = LEAD_IN_SECONDS + offset + (beat + duration_beats) * 60.0 / bpm
                    if end_when >= duration:
                        fail(f"{path}: difficulty {did!r} note {i} hold ends at beat {beat + duration_beats} ({end_when:.2f} s), past the end of the {duration} s song.")
            else:
                fail(f"{path}: difficulty {did!r} note {i} has type {ntype!r}, but notes are \"tap\" or \"hold\".")
            if (beat, lane) in seen:
                fail(f"{path}: difficulty {did!r} has two notes at beat {beat} lane {lane}.")
            seen.add((beat, lane))
            placed.append((lane, beat, duration_beats if ntype == "hold" and is_number(duration_beats) else None))
            if bpm is not None and duration is not None:
                when = LEAD_IN_SECONDS + offset + beat * 60.0 / bpm
                if when >= duration:
                    fail(f"{path}: difficulty {did!r} note {i} at beat {beat} lands at {when:.2f} s, past the end of the {duration} s song.")
        placed.sort(key=lambda item: (item[0], item[1]))
        for (lane_a, beat_a, dur_a), (lane_b, beat_b, _dur_b) in zip(placed, placed[1:]):
            if lane_a == lane_b and dur_a is not None and beat_b < beat_a + dur_a:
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
    if not chart_files and not theme_files:
        fail("no chart files found under charts/ and no theme files under themes/.")
    listed_paths = set()
    listed_theme_paths = set()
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
    if errors:
        print(f"{len(errors)} problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {len(chart_files)} chart(s), {len(theme_files)} theme(s), and the listing validate.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
