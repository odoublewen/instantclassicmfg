---
name: add-tape
description: Add a new mix tape to the catalog from a photo/scan of its handwritten liner notes. Transcribes the tracks into data/mix_tapes.yaml, files the images, and builds the Spotify playlist. Use when the user says /add-tape or asks to add/transcribe a tape.
argument-hint: <liner photo> [cassette photo]
---

# Add a mix tape from a liner-notes photo

Arguments: `$ARGUMENTS` (liner photo path first, optional cassette photo second). If none were given, ask for the liner photo path.

The liner notes are hand-lettered by one person in a neat but idiosyncratic, compressed style. You (the vision model) are the OCR. Use your knowledge of popular music from the 1950s–2000s to resolve ambiguous letters: the right answer is almost always a real song by a real artist.

## Steps

1. **Next id**: `grep -E '^- id:' data/mix_tapes.yaml | awk '{print $3}' | sort -n | tail -1`, then add 1. Call it `N`.

2. **File the images**: `mkdir -p static/images/mix-tapes/N` and copy the liner photo to `static/images/mix-tapes/N/liner.jpg` and the cassette photo (if given) to `cassette.jpg`. Hugo hard-codes these names and they must be real JPEGs.
   - **HEIC (iPhone photos)**: convert, don't copy: `heif-convert -q 85 IMG_1234.HEIC static/images/mix-tapes/N/liner.jpg` (from the `libheif-examples` package; it applies the photo's rotation). Leave the original HEIC where it was, and remind the user it's not in the repo.
   - **Size**: existing images are about 2500 px on the long side and 0.3–1.7 MB. If a JPEG is over ~3 MB, shrink it: `uv run --with pillow python -c "from PIL import Image; im=Image.open('F'); im.thumbnail((2500,2500)); im.save('F', quality=85)"` (with `F` the filed path).
   - Any other format (PNG, PDF scan): ask the user before converting.

3. **Read the liner image** with the Read tool. If text is too small, crop or zoom: `uv run --with pillow python -c ...` into the scratchpad, never into the repo. Then transcribe it following the **conventions** below.

4. **Show the draft before writing it**: show the full YAML entry, then a review table of every line you are not certain about:

   | Side | Written on card | My reading | Why unsure |
   |---|---|---|---|

   Include any ditto marks you resolved, abbreviations you expanded, and spellings you corrected. Ask the user to confirm or correct. Apply their corrections.

5. **Append** the entry to the end of `data/mix_tapes.yaml` (Edit or `cat >>`, not a full YAML rewrite, so formatting of earlier entries is untouched). Do not add `spotify_playlist`; the CLI adds it.

6. **Dry-run Spotify matching**: `uv run icm make-playlists data/mix_tapes.yaml --dryrun`. Read the "Unmatched tracks" summary at the end and any low-score matches for the new tape. For each miss, suggest a fix (a misread title, an alternate artist credit, or a track that simply isn't on Spotify) and, once the user agrees, edit the entry and re-run the dry run.

7. **Create the playlist** when the user says go: `uv run icm make-playlists data/mix_tapes.yaml`. (Needs `.env` with Spotify credentials; the first run opens a browser for OAuth.) Confirm the new `spotify_playlist:` id was written to the entry.

8. **Offer** to preview (`hugo server`, if installed) and to commit + push. Only commit and push when the user says yes. Pushing to `master` triggers the GitHub Actions deploy to instantclassicmfg.com.

## Conventions (match existing entries)

Entry shape:

```yaml
- id: N
  title: 'Miscellaneous #146 [6-22-88]'
  date: YYYY-MM-DD          # today's date (when it was added to the site), not the tape's date
  tags: [1980s, rock]       # decade of the tape + 1-2 genre tags; reuse existing tags where possible
  comment: ''
  side_a:
  - Song Title -- Artist Name
  side_b:
  - Song Title -- Artist Name
```

- **title**: the label/spine text in title case, plus the tape's date in brackets if one is written, using the writer's own format: `Blues #11 [7-85]`, `Quiet Jazz [4-82 revised 10-82]`, `Miscellaneous [1979]`. Ignore the brand/tape type (TDK SA C-90, maxell XLII-S 90) and the circled initials. Quote the title in YAML if it contains `#`, `:` or starts with `[`.
- **tags**: existing tags include `1970s`, `1980s`, `1990s`, `2000s`, `rock`, `blues`, `soul`, `jazz`, `covers`, `country and western`. Run `grep tags: data/mix_tapes.yaml` for the current set.
- **Track lines**: `Title -- Artist`, with ` -- ` (space, two hyphens, space) as the separator. The card uses a single dash `-` between title and artist.
- **Sides**: two columns, left = Side A, right = Side B. Some J-cards have a second "A / B" block lower down; that is a continuation of the same sides, not new sides.
- **Wrapped lines**: an indented second line continues the entry above it (often just the artist). Join them.
- **Ditto marks** (`"` or `''` under an artist) mean the same artist as the line above. A title with no artist on a tape whose title names artists (e.g. "Hank Williams / Johnny Cash / Women") gets its artist from that context and music knowledge.
- **Artists**: expand abbreviations to the full name: `N. Young` → `Neil Young`, `Allman Bros.` → `Allman Brothers`, `L. Lynn` → `Loretta Lynn`, `J.L. Lewis` → `Jerry Lee Lewis`, `E.L. Harris` → `Emmylou Harris`, `CDMF` → `Coulson, Dean, McGuinness, Flint`. Keep duo credits as written (`Townshend & Lane`).
- **Titles**: use the song's real, commonly-known title (fix misspellings, complete obviously shortened titles: `Don't Come Home` → `Don't Come Home A-Drinkin'`), but **flag every such change in the review table**. If you can't identify the song, transcribe the letters as best you can and flag it; never invent a plausible-sounding song.
- **Single-artist tapes** (one artist for the whole tape): add a top-level `artist: Name` after `title`, and list **bare titles** without ` -- Artist` (see ids 3 and 13).

## Worked examples

Compare these images with their entries in `data/mix_tapes.yaml` if you're unsure about the style:

- `static/images/mix-tapes/0/liner.jpg` → id 0: plain two-column card, ditto mark (`Baker Street - "` → Gerry Rafferty), wrapped artists, `N. Young`, `Allman Bros.`, spine `MISCELLANEOUS 1979` → `Miscellaneous [1979]`.
- `static/images/mix-tapes/8/liner.jpg` → id 8: side A has no artists (they come from the title), side B abbreviations and dittos (`Crazy - "` → Patsy Cline), date `4-83` on the spine.
- `static/images/mix-tapes/14/liner.jpg` → id 14: printed J-card with a second A/B block that continues each side, initialism artist `CDMF`.
- `static/images/mix-tapes/13/` → id 13: single-artist tape format.
