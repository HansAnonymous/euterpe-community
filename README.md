# The Studio

The shared community place for [Euterpe](https://euterpe-kappa.vercel.app/),
a web rhythm game. This repo holds chart files plus one `index.json`
listing. The game fetches the listing and plays charts straight from
here. No server, no accounts, no cost.

## The rules

- **Charts only. No audio is hosted here.** A chart for an uploaded
  song names that song by its SHA-256 fingerprint
  (`"sha256:<64 lowercase hex>"` in the chart's `audio` field), and
  the player must have that audio file in a local song library.
  First Light charts play right away, since First Light is built
  into the game.
- **The moderator merges.** A submission opens as pull requests;
  the moderator reviews and merges them, chart file first, then the
  listing entry, so the listing never points at a chart that is not
  there yet. Merged charts show up in The Studio within minutes.
  Anything off, broken, or not the submitter's to share does not get
  merged.
- **One chart per folder.** Each chart lives at
  `charts/<slug>/chart.json`, where the slug is the chart title in
  lowercase with spaces as hyphens. The chart file is a v1 chart
  file; the format is documented in the game repo, and the editor
  in the game writes it.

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

## Submission fields

The chart file carries the song metadata and the song theme; the
listing entry mirrors them, so the listing can search, filter, and
badge without downloading every chart. The validator cross-checks
the mirror, and a mismatch fails with a plain reason.

Chart file fields, beyond the v1 core (format version, title,
BPM, duration, audio, difficulties):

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
- The core mirrors stay as before: BPM, duration, audio,
  fingerprint, start offset, format version, difficulty count,
  and `chartSha256` over the chart file's exact bytes.

## How to play a shared chart

Open **The Studio** in the game menu and tap a chart. First Light
charts play immediately. A chart for an uploaded song checks the
local song library for a song with that fingerprint: a match plays
(the local copy must have the same start offset the chart was made
with, or the game says so instead of playing out of time); no
match names the file it needs and offers an upload, then hashes
the upload and checks it matches before playing.

## Repo layout

- `index.json`: the listing the game reads, one entry per chart.
- `charts/<slug>/chart.json`: one chart file per folder.
- `scripts/validate.py`: the validator the checks run. It mirrors
  the game's own validators, so a chart that passes here plays in
  the game and the listing entry describes it honestly. Running it
  locally before a submission takes one command:
  `python3 scripts/validate.py`.
- `.github/workflows/validate.yml`: runs the validator on every
  pull request that touches charts or the listing.

## A note on the validator

The game's real validators live in the private game repo, so this
repo cannot run them directly. `scripts/validate.py` is a
self-contained Python mirror of their rules: chart format and note
rules, fingerprint form, genre and tags caps and normalization,
embedded theme definition and bounds, theme reference form, and
the listing mirrors for metadata and the theme summary. If the two
ever disagree, the game's validators are the authority, and the
chart that fails in the game is the one that needs fixing.
