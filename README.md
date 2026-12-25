# The Studio

The shared community place for [Euterpe](https://euterpe-kappa.vercel.app/),
a web rhythm game. This repo holds chart files, theme files,
created song definitions, engine definitions, and one `index.json` listing. The
game fetches the listing, plays charts straight from here,
and installs themes and created songs into the inventory.
No server, no accounts, no cost.

## The rules

- **Charts, themes, created song definitions, and engines. No audio is hosted here.**
  A chart for an uploaded song names that song by its SHA-256
  fingerprint (`"sha256:<64 lowercase hex>"` in the chart's
  `audio` field), and the player must have that audio file in
  a local song library. First Light charts play right away,
  since First Light is built into the game. A chart on a
  created song names the definition by hash
  (`"created:<64 lowercase hex>"`), and the definition lists
  beside the chart, so a player installs both and plays with
  no audio file.
- **The moderator merges.** A submission opens as pull requests;
  the moderator reviews and merges them, content files first,
  then the listing entry, so the listing never points at a
  file that is not there yet. A chart with its created song
  merges definition file, chart file, then listing entries.
  Merged content shows up in The Studio within minutes.
  Anything off, broken, or not the submitter's to share does not get
  merged.
- **One chart per folder.** Each chart lives at
  `charts/<slug>/chart.json`, where the slug is the chart title in
  lowercase with spaces as hyphens. The chart file is a v1 or v2
  chart file; the format is documented in the game repo, and the
  editor in the game writes v2.
- **One created song per folder.** Each song definition lives at
  `songs/<slug>/song.json`, where the slug is the song title in
  lowercase with spaces as hyphens. The file is the canonical
  definition text exactly, with no trailing newline, so its
  SHA-256 hash is the definition identity the listing entry
  and any chart reference name. A definition is data only:
  title, author, genre and tags, BPM, key, scale, swing,
  tracks, patterns, and sections, with strict caps. The game
  renders it in the browser; no audio travels.
- **One theme per folder.** Each theme lives at
  `themes/<slug>/theme.json`, where the slug is the theme name in
  lowercase with spaces as hyphens and matches the theme id. A
  theme is data only: a palette, a layout, a background effect,
  character fields, and optional conditional song rules. Known
  fields only, so no image assets, no URLs, nothing executable.

## How to share a chart

1. In the game, open **Share** from the chart editor or from The
   Studio, pick the chart, and check the title, author,
   description, genre, and tags.
2. **Prepare submission** validates the chart and prepares two
   GitHub links: step 1 creates `charts/<slug>/chart.json`, and
   step 2 adds the listing entry to `index.json`. A chart too
   large to prefill rides the copy buttons or the bundle download
   beside a plain editor link instead.
3. Submit both proposals, chart file first. The checks run
   `scripts/validate.py`, which validates every chart and checks
   each listing entry against its chart file. Fixing anything it
   flags keeps the submission mergeable.
4. The moderator merges both, in order. The chart is in The Studio.

## How to share a created song

1. In the game, open **Share** from Music Creator, from a
   created song row in the Library, or from The Studio,
   choose **Song**, pick the song, and check the title,
   author, description, genre, and tags. The share fields
   are the identity that ships.
2. **Prepare submission** validates the definition in the
   game, canonicalizes it, and prepares two GitHub links:
   step 1 creates `songs/<slug>/song.json`, and step 2 adds
   the listing entry to `index.json`, inside the songs list.
   A definition too large to prefill rides the copy buttons
   or the bundle download instead. The song file text is
   canonical exactly, with no trailing newline; pasting it
   through an editor that adds one fails validation plainly,
   since the file hash names the definition itself.
3. Submit both proposals, song file first. The checks run
   `scripts/validate.py`, which validates every definition
   and checks each song entry against its file.
4. The moderator merges both, in order. The song is in The
   Studio, ready to preview, install, chart, and generate
   against.

Sharing a chart on a created song carries the definition
with it. When the same definition hash is already listed,
the chart shares in the usual two proposals and its listing
entry summarizes the listed song. When it is not listed,
Prepare submission makes three proposals in merge order:
1 the song definition file, 2 the chart file, 3 one listing
edit carrying the song entry in the songs list and the
chart entry in the charts list. The validator refuses a
chart naming a definition with no listed song entry, so the
pair always lands together.

## How to share a theme

1. In the game, open **Share** from The Studio or from a theme card
   in the inventory, choose **Theme**, pick the theme, and check
   the name, author, and description.
2. **Prepare submission** validates the theme and prepares two
   GitHub links: step 1 creates `themes/<slug>/theme.json`, and
   step 2 adds the listing entry to `index.json`, inside the
   themes list. A theme too large to prefill rides the copy
   buttons or the bundle download beside a plain editor link
   instead.
3. Submit both proposals, theme file first. The checks run
   `scripts/validate.py`, which validates every theme and checks
   each listing entry against its theme file.
4. The moderator merges both, in order. The theme is in The Studio,
   ready to install into the inventory and apply.

## Submission fields

The chart file carries the song metadata and the song theme; the
listing entry mirrors them, so the listing can search, filter, and
badge without downloading every chart. The validator cross-checks
the mirror, and a mismatch fails with a plain reason.

Chart file fields, beyond the core (format version, title,
BPM, duration, audio, difficulties):

- Format v2: `formatVersion: 2` with `mode` `"standard"`,
  `"taiko"`, or `"taiko-vert"`. A standard chart carries
  `lanes` per difficulty (3 to 8, absent means 4) and hold
  notes (`type: "hold"` with `durationBeats` above 0, tail
  inside the song). Notes stay inside the lane count, no head
  sits inside a hold body in the same lane (a head exactly at
  the tail is allowed), and the note cap is 500 per lane. A
  Taiko chart plays on one drum track: each note carries
  `kind` `"don"` or `"ka"` instead of a lane, with no holds,
  no two notes at one beat, no `lanes` field, and a cap of
  2000 notes per difficulty. Wrong-mode fields fail plainly
  both ways. Panels is format v3: a difficulty carries
  `playfield: "panels"`, `panelSet` four, five, or nine, and
  `direction` up or down. Notes are `panel-tap`, `panel-hold`,
  `avoid`, and two-panel `jump`. An avoid note under a hold on
  the same panel fails. The listing mirrors `playfield`,
  `panelSet`, `direction`, `avoidCount`, and `jumpCount`.
  Style format v2 adds `playfields`, `panelSet`, `hud`,
  `fail`, `sectionFloorPct`, `progression`, and `gradeBy`;
  the listing mirrors `playfields` and `panelSet`.
  A v1 chart is standard mode, 4 lanes, all taps,
  and v2 fields in a v1 file fail validation plainly. Pulse
  fails until its slice lands.

- `genre`: optional. A string trimming to 1-40 characters, casing
  kept as written. Absent means no genre.
- `tags`: optional. A list of at most 8 strings, each trimming to
  1-24 characters. Tags normalize to lowercase, trimmed, and
  deduped. Absent or empty means no tags.
- `theme`: optional. An embedded theme definition, the same shape
  as a theme file (format version, id, name, author, layout,
  palette, and the optional background effect, character fields,
  semantic colors, conditional song rules, and effects level).
  At most 8192 bytes serialized, known theme fields only, top
  level and palette: no assets, no URLs, nothing executable. An
  invalid embedded theme fails validation, even though play would
  fall through to the next look, so a submission never claims a
  look the chart will not wear.
- `themeRef`: optional. A theme id string trimming to 1-128
  characters, no control characters, resolved against built-in
  and local themes in the same id space.
- `generated`: optional, format v2. The procedural seed record
  of a generated chart: `generator` `"euterpe-procedural-v1"`,
  `seed` (3-32 lowercase letters, digits, and hyphens), `mode`
  matching the chart, `lanes` matching a standard chart and
  absent for Taiko, `density` 5-100, `holdChance` 0-80 (0 for
  Taiko), and `durationBeats`, the generated span holding every
  note of the single difficulty. The same seed and parameters
  regenerate the identical chart in the game. No listing entry
  field mirrors it; the record travels in the chart file.

Listing entry fields mirror the chart:

- `genre` and `tags` carry the same normalized values as the
  chart file, or stay out on both sides. An entry claiming
  metadata the chart lacks, or a chart carrying metadata the
  entry omits, fails.
- `theme` is the theme summary, present exactly when the chart
  carries a song theme. A valid embedded theme summarizes as
  `kind: "embedded"` with matching name, author, and preview
  palette (background, surface, primary, accent, secondary). A
  reference alone summarizes as `kind: "reference"` with a
  matching `ref`. Both present summarizes as embedded. No song
  theme means no summary. Summary name and author cap at 128
  characters; summary palette keys stay inside the preview set
  with hex colors.
- `mode`, `lanes`, and `holdCount` mirror a v2 chart: the mode,
  one lane count per difficulty, and the total hold count. A
  Taiko entry mirrors `lanes` as one track per difficulty,
  `holdCount` 0, and `donCount` and `kaCount` totals; a
  standard entry carrying don or ka counts fails. A v1 entry
  leaves them out, or carries standard, 4 lanes per
  difficulty, and 0 holds.
- The core mirrors stay as before: BPM, duration, audio,
  fingerprint, start offset, format version, difficulty count,
  and `chartSha256` over the chart file's exact bytes.

A chart on a created song carries `audio` as
`"created:<definition hash>"`, `audioSha256: null`,
`startOffsetSeconds: 0`, `songTitle` matching the definition
title, BPM matching the definition, and a `song` summary
(`id`, `title`, `author`, `definitionSha256`, `path`)
mirroring the listed song entry. The definition must list
beside the chart: a chart naming a hash with no song entry
fails, and a song summary on a chart that does not play on a
created song fails.

Song entries live in the `songs` list beside `charts` and
`themes`, with `type: "song"`. The entry mirrors the
definition, so Discover can preview, search, and badge
without downloading every definition:

- `title`, `author`, `genre`, and `tags` match the
  definition, with genre and tags present exactly when the
  definition carries them.
- `bpm`, `key`, and `scale` match the definition.
  `durationSeconds` is the whole timeline, lead-in and tail
  included. `trackCount`, `patternCount`, `sectionCount`,
  `bars`, and `noteCount` count the definition, and
  `formatVersion` matches it (1 or 2).
- `path` is `songs/<id>/song.json`, `description` caps at
  1000 characters, `submitted` is a date, and `songSha256`
  is over the definition file's exact bytes. Known entry
  fields only. Every song file needs an entry, and every
  entry needs its file.

Theme entries live in the `themes` list beside `charts`, with
`type: "theme"`. The entry mirrors the theme file, so Discover can
preview, search, and badge without downloading every theme:

- `id`, `name`, and `author` match the theme file; `title` mirrors
  `name`. The id is a slug of at most 128 characters, and name and
  author trim to 1-128 characters.
- `layout` matches the file. `backgroundEffect` and the character
  fields (`typography`, `shape`, `density`, `motion`) carry the
  file values with defaults filled the way the game reads them,
  and `characterSummary` is the four character labels in one line.
- `palette` is the eight-color preview subset (background,
  surface, surfaceHighlight, primary, accent, secondary, text,
  textDim) matching the file, so the preview mock wears the theme
  tokens before install.
- `effectsLevel` is present exactly when the theme file carries
  it. `formatVersion` matches the file, `description` caps at
  1000 characters, `submitted` is a date, and `themeSha256` is
  over the theme file's exact bytes. Known entry fields only.

## How to install a shared theme

Open **The Studio** in the game menu, browse **Discover**, and tap
a theme. The preview mock wears the theme tokens. **Install**
downloads the theme file, checks it against the listing hash,
validates it, and stores it in the inventory, where it applies,
hides, and removes like a local theme. A chart referencing a
listed theme offers the same Install action in chart detail, and
the reference resolves once the theme is installed.

## How to install a shared created song

Open **The Studio** in the game menu, browse **Discover**,
and tap a song. Detail states BPM, key, scale, length,
tracks, patterns, and sections, and Preview renders the
definition in place. **Install** downloads the definition,
checks it against the listing hash, validates it strictly,
and stores it in the inventory and the Library as an
ordinary created song: the picker, chart editor, and
Generate carry it at exact BPM with zero offset. Hide,
remove, update, and delisted states match charts and
themes. An edited definition is a new hash version and
installs beside the old, so charts keep the exact song they
name.

## How to play a shared chart

Open **The Studio** in the game menu and tap a chart. First Light
charts play immediately. A chart on a created song states
the missing definition plainly when it is not in the
browser and offers **Install song**; after install the
chart plays instantly, no audio file needed. A chart for an uploaded song checks the
local song library for a song with that fingerprint: a match plays
(the local copy must have the same start offset the chart was made
with, or the game says so instead of playing out of time); no
match names the file it needs and offers an upload, then hashes
the upload and checks it matches before playing.

## Repo layout

- `index.json`: the listing the game reads, one entry per chart,
  per theme, and per created song.
- `charts/<slug>/chart.json`: one chart file per folder.
- `themes/<slug>/theme.json`: one theme file per folder.
- `songs/<slug>/song.json`: one created song definition per
  folder, canonical text exactly, no trailing newline.
- `scripts/validate.py`: the validator the checks run. It mirrors
  the game's own validators, so a chart that passes here plays in
  the game and the listing entry describes it honestly. Running it
  locally before a submission takes one command:
  `python3 scripts/validate.py`.
- `.github/workflows/validate.yml`: runs the validator on every
  pull request that touches charts, themes, songs, or the listing.

## A note on the validator

The game's real validators live in the private game repo, so this
repo cannot run them directly. `scripts/validate.py` is a
self-contained Python mirror of their rules: chart format v1 and
v2 and note rules (lanes, holds, overlaps, scaled caps,
Taiko kinds and one-track rules),
fingerprint and created definition reference forms, genre and
tags caps and normalization, embedded and shared theme
definitions and bounds, theme reference form, created song
definition shape, caps, and canonical text, and the listing
mirrors for metadata, the theme summary, theme entries, song
entries, and the chart song summary. If the two
ever disagree, the game's validators are the authority, and the
chart that fails in the game is the one that needs fixing.


## Engines

An engine definition lives at `engines/<id>/engine.json` and
lists in the `engines` list of `index.json` with type
`engine`. The file is the canonical definition text exactly,
sorted-key compact JSON with no trailing newline, so its
SHA-256 is the definition identity rooms exchange. Rules are
data only: judgement windows, scoring, lives, elimination,
cut line, win condition, capacity, ghost tap, and combo
behavior, all bounded. The validator checks the definition,
the canonical text, the hash, and the listing mirrors.

## Chart format v3

The validator accepts format v3 charts: sections with
phases and title cards, captions, tempo points, and
scroll points, with the same bounds the game enforces.
Note, section, and caption times read the tempo map.
Tempo changes refuse on uploaded audio fingerprints and
work on First Light and created songs. A listing entry
may carry `calculated` and `calculatorVersion` mirrors
for the hardest difficulty; the validator recomputes
them from the chart file. Style definitions still live
under `engines/` with listing type `engine`. That path
is internal and stable.


## Runner Layout

The validator accepts Runner charts: format v3,
playfield `runner`, 3 to 5 lanes, and collect, obstacle,
action-gate, and lane-gate notes with `clearBy`,
`needs`, and `action` where each kind carries them.
Reachability checks run with the same possible-lane
logic the game uses, and an impossible beat is named.
Listing entries for Runner charts mirror playfield
`runner` and the four kind counts. Generated Runner
seed records carry lanes 3 to 5 and hold chance 0.
Calculated difficulty reads runner lane changes,
actions, and obstacle chains. Style definitions accept
baseMode `runner` and the v2 timing fields
`laneChangeBeats`, `jumpBeats`, and `slideBeats`, with
listing mirrors when a definition carries them. Timing
fields ride canonical text only when present, so older
v2 Style hashes do not move.
