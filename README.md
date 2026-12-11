# The Studio

The shared community place for [Euterpe](https://euterpe-kappa.vercel.app/),
a web rhythm game. This repo holds chart files plus one `index.json`
listing. The game fetches the listing and plays charts straight from
here. No server, no accounts, no cost.

## The rules

- **Charts only. No audio is hosted here.** A chart for a song you
  uploaded names that song by its SHA-256 fingerprint
  (`"sha256:<64 lowercase hex>"` in the chart's `audio` field), and
  the player must have that audio file in their own song library.
  First Light charts play right away, since First Light is built
  into the game.
- **Hans moderates by merging.** Open a pull request; Hans reviews
  it and merges it. Merged charts show up in The Studio within
  minutes. Anything off, broken, or not yours to share does not get
  merged.
- **One chart per folder.** Each chart lives at
  `charts/<slug>/chart.json`, where the slug is the chart title in
  lowercase with spaces as hyphens. The chart file is a
  [v1 chart file](https://github.com/HansAnonymous/euterpe/blob/main/CHART_FORMAT.md)
  (the game repo is private; the format is documented there, and the
  editor in the game writes it for you).

## How to share a chart

1. In the game, open the **Chart editor** and finish your chart.
2. Fill in **Author** and **Description**, then **Export for
   sharing**. It downloads two files: `<slug>.json` (the chart, with
   its song named by fingerprint) and `<slug>.meta.json` (the listing
   entry for this chart).
3. Fork this repo. Create `charts/<slug>/`, put the chart in as
   `chart.json`, and paste the metadata entry into `index.json`
   (inside the `charts` array).
4. Open a pull request. The checks run `scripts/validate.py`, which
   validates every changed chart and checks the listing entry
   against it: the file hash, the BPM and length, the fingerprint,
   and the difficulty count. Fix anything it flags.
5. Hans merges it. Your chart is in The Studio.

## How to play a shared chart

Open **The Studio** in the game menu and tap a chart. First Light
charts play immediately. A chart for an uploaded song checks your
song library for a song with that fingerprint: if you have it, it
plays (your copy must have the same start offset the chart was made
with, or the game says so instead of playing out of time); if you
do not, the game names the file it needs and lets you upload it,
then hashes the upload and checks it matches before playing.

## Repo layout

- `index.json` — the listing the game reads: one entry per chart.
- `charts/<slug>/chart.json` — one chart file per folder.
- `scripts/validate.py` — the validator the checks run. It mirrors
  the game's own Rust validator, so a chart that passes here plays
  in the game. Run it locally before opening a PR:
  `python3 scripts/validate.py`.
- `.github/workflows/validate.yml` — runs the validator on every
  pull request that touches charts or the listing.

## A note on the validator

The game's real validator is Rust and lives in the private game
repo, so this repo cannot run it directly. `scripts/validate.py`
is a self-contained Python mirror of its rules (same format checks,
same note rules, same fingerprint form). If the two ever disagree,
the game's validator is the authority, and the chart that fails in
the game is the one that needs fixing.
