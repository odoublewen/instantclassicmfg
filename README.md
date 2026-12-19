# Instant Classic Mfg.

Catalog of MCM's mix tapes (1970s–2000s), published at <https://instantclassicmfg.com/>.

- `data/mix_tapes.yaml`: one entry per tape (title, tags, side A/B tracks, Spotify playlist id)
- `static/images/mix-tapes/<id>/liner.jpg`, `cassette.jpg`: scans/photos, keyed by tape id
- `content/mix-tapes/_content.gotmpl` + `layouts/mix-tapes/single.html`: Hugo turns each YAML entry into a page
- `src/icm/`: the `icm` CLI that matches tracks on Spotify and creates playlists

## Adding a tape

1. Photograph or scan the liner notes (and the cassette).
2. In Claude Code, run `/add-tape path/to/liner.jpg path/to/cassette.jpg`.
   Claude reads the handwriting, files the images under the next id, shows a draft entry with a list of uncertain lines for you to check, then appends it to `data/mix_tapes.yaml`.
3. Claude dry-runs the Spotify match (`uv run icm make-playlists data/mix_tapes.yaml --dryrun`), helps fix misses, then creates the playlist.
4. Commit and push to `master`. GitHub Actions builds the Hugo site and deploys it to the `gh-pages` branch.

## Setup

Requires [uv](https://docs.astral.sh/uv/) (and optionally Hugo for local preview: `hugo server`).

```sh
uv sync
uv run icm make-playlists data/mix_tapes.yaml --dryrun
```

Create a `.env` (git-ignored) with your Spotify app credentials:

```sh
SPOTIPY_CLIENT_ID=...
SPOTIPY_CLIENT_SECRET=...
SPOTIPY_REDIRECT_URI=http://127.0.0.1:8888/callback
```

`icm make-playlists` skips tapes that already have a `spotify_playlist`, and skips creating a playlist when fewer than `--min-hit-rate` (default 70%) of tracks match. It ends with a summary of unmatched tracks.

To rebuild existing playlists after fixing track names (or after matcher improvements), use `--refresh`: it re-matches every tape that has a `spotify_playlist` and replaces that playlist's tracks and name in place, so the ids and site embeds stay the same. Deleting a tape's `spotify_playlist` line instead creates a brand-new playlist on the next run, and the old one stays in your Spotify account.

```sh
uv run icm make-playlists data/mix_tapes.yaml --refresh --dryrun   # preview
uv run icm make-playlists data/mix_tapes.yaml --refresh
```
