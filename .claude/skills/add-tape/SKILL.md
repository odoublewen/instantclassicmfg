---
name: add-tape
description: Add one or more mix tapes to the catalog from photos/scans of their handwritten liner notes. Transcribes the tracks into data/mix_tapes.yaml, files the images, and builds the Spotify playlist. Use when the user says /add-tape or asks to add/transcribe a tape.
argument-hint: <liner photo> [cassette photo] [more liner photos] [next tape's photos ...]
---

# Add mix tapes from liner-notes photos

Arguments: `$ARGUMENTS`: the photos for one tape (usually the liner photo first and an optional cassette photo second) or for several tapes at once (e.g. `/add-tape ~/PXL*`). If none were given, ask for the liner photo path. Some J-cards are written on both sides, so there may be more than one liner photo: look at each photo to tell which is which, and ask if any are missing. A user may also send the back of the card later, after you have started.

The liner notes are hand-lettered by one person in a neat but idiosyncratic, compressed style. You (the vision model) are the OCR. Use your knowledge of popular music from the 1950s–2000s to resolve ambiguous letters: the right answer is almost always a real song by a real artist.

## Steps

0. **Group the photos into tapes** (always, even for one tape):
   - Sort the paths by filename. Phone names (Pixel datestamps, iPhone serial numbers) sort in shooting order whatever their format, so this order is reliable.
   - Make a small thumbnail of each photo in the scratchpad (about 600 px) and Read it. Label each one: liner front, liner back, or cassette.
   - Each liner front starts a new tape; the cassette and back-of-card photos that follow it belong to that tape. The usual batch is interleaved: liner, cassette, liner, cassette, ...
   - Show the grouping as a short list (`Tape 1 (id N): PXL_..._181601852 liner, PXL_..._181607907 cassette`) and wait for the user to confirm it before filing anything.
   - If the photos don't pair up (a tape with no liner, two cassettes in a row, a photo you can't classify), ask rather than guess.

1. **Next id**: `grep -E '^- id:' data/mix_tapes.yaml | awk '{print $3}' | sort -n | tail -1`, then add 1. Call it `N`. For a batch, assign ids up front in photo order: the first tape is `N`, the next `N+1`, and so on.

**Several tapes**: run steps 2–5 for one tape at a time, in id order: file and crop its images, transcribe it, show its draft and review table, apply the user's corrections, and append it before starting the next tape. Keep each review to one tape so corrections can't land on the wrong tape. Then run steps 6–8 once for the whole batch.

2. **File the images**: `mkdir -p static/images/mix-tapes/N`, then write the liner photo to `static/images/mix-tapes/N/liner.jpg` and the cassette photo (if given) to `cassette.jpg`. Hugo hard-codes these names, shows only one liner image, and both must be real JPEGs. Leave the originals where they were, and remind the user they're not in the repo.
   - **Check the real format first**: `file IMG_*`. The extension can lie: iPhone files named `.HEIC` are sometimes JPEGs, and `heif-convert` then fails with "is a JPEG image".
   - **Real HEIC**: `heif-convert -q 85 IMG_1234.HEIC static/images/mix-tapes/N/liner.jpg` (from the `libheif-examples` package; it applies the photo's rotation).
   - **JPEG**: copy it, or resize it if it's over ~3 MB. Existing images are about 2500 px on the long side and 0.3–1.7 MB. Always apply the EXIF rotation when re-saving, or the photo can come out sideways:
     ```
     uv run --with pillow python -c "from PIL import Image, ImageOps; im=ImageOps.exif_transpose(Image.open('SRC')).convert('RGB'); im.thumbnail((2500,2500)); im.save('DST', quality=85)"
     ```
   - **Two-sided liner (front and back photos)**: stitch them side by side into the one `liner.jpg`, front on the left. Scale the back to the front's height, leave a 40 px white gutter, and cap the result at 3200 px wide so the writing stays legible:
     ```
     uv run --with pillow python -c "
     from PIL import Image, ImageOps
     f=ImageOps.exif_transpose(Image.open('FRONT')).convert('RGB')
     b=ImageOps.exif_transpose(Image.open('BACK')).convert('RGB')
     b=b.resize((round(b.width*f.height/b.height), f.height))
     c=Image.new('RGB',(f.width+b.width+40,f.height),'white'); c.paste(f,(0,0)); c.paste(b,(f.width+40,0))
     c.thumbnail((3200,3200)); c.save('static/images/mix-tapes/N/liner.jpg',quality=85)"
     ```
     Read a downsized copy in the scratchpad to check the result (see id 15).
   - Any other format (PNG, PDF scan): ask the user before converting.
   - **Crop every image** to the card or cassette, with only a thin margin of background (about 10–30 px at full size) and nothing cut off. Phone photos usually show a lot of table; the older images (ids 0, 12, 14) show the style. Pick the box by drawing a labelled pixel grid on a downsized copy in the scratchpad and reading the card's edges off it. Then build a strip of each edge of the trial crop at full resolution and Read it, to check that no corner, edge or handwriting is clipped (the last line is often written on the card's bottom edge). Crop before resizing: pass `.crop((L,T,R,B))` after `exif_transpose(...)` in the commands above. For a two-sided liner, crop the front and back separately, then stitch them. Ids 16 and 17 were re-cropped this way after they were added uncropped.

3. **Read the liner image** with the Read tool. If text is too small, crop or zoom: `uv run --with pillow python -c ...` into the scratchpad, never into the repo. For a two-sided liner, read each original photo separately rather than the stitched one, which is lower resolution. Then transcribe it following the **conventions** below.

4. **Show the draft before writing it**: show the full YAML entry, then a review table of every line you are not certain about:

   | Side | Written on card | My reading | Why unsure |
   |---|---|---|---|

   Include any ditto marks you resolved, abbreviations you expanded, and spellings you corrected. Ask the user to confirm or correct. Apply their corrections.

5. **Append** the entry to the end of `data/mix_tapes.yaml` (Edit or `cat >>`, not a full YAML rewrite, so formatting of earlier entries is untouched). Do not add `spotify_playlist`; the CLI adds it.

6. **Dry-run Spotify matching**: `uv run icm make-playlists data/mix_tapes.yaml --dryrun`. Read the "Unmatched tracks" summary at the end and every match for the new tape with a score below 1.00. The matcher rejects a hit unless the title and the artist each match on their own, so a song that isn't on Spotify shows up as a miss, not as a different song. Still check what each low score actually picked.
   For each miss, look for the recording on Spotify before calling it missing:
   ```
   uv run python -c "
   from icm.mix_tapes import MixTapeBuilder
   b = MixTapeBuilder()
   for q in ['QUERY 1', 'QUERY 2']:
       print('==', q)
       for it in b._search(q)[:6]: print('  ', it['name'], '|', ', '.join(a['name'] for a in it['artists']), '|', it['album']['name'])
   "
   ```
   Try the title plus the artist's surname, `artist:Name` alone, and the album the cover came from. Typical fixes from past tapes:
   - **Spotify's credit differs from the card**: `Tompall Glaser` → `Tompall & The Glaser Brothers`.
   - **A guest singer in the credit**: `Keith Richards & Sarah Dash` matched the Rolling Stones; `Keith Richards` found the live X-Pensive Winos recording she sang on.
   - **Spotify's title differs**: MDC's cover is listed as `Deep In The Heart`.
   - **Not on Spotify at all**: tribute-album tracks often aren't (Rod Stewart's `Your Song` from *Two Rooms*). Leave the line as written; it stays a reported miss.

   Propose the fixes, and once the user agrees, edit the entry and re-run the dry run. For a batch, list misses and fixes under each tape's id and title.

7. **Create the playlist** when the user says go: `uv run icm make-playlists data/mix_tapes.yaml`. (Needs `.env` with Spotify credentials; the first run opens a browser for OAuth.) It skips tapes that already have a playlist, so one run covers a whole batch. Confirm the new `spotify_playlist:` id was written to each new entry.

8. **Offer** to preview and to commit + push. Only commit and push when the user says yes. Pushing to `master` triggers the GitHub Actions deploy to instantclassicmfg.com; pull requests only build.
   - **Commits**: one commit per tape, `Add mix tape N: Title`, holding that tape's images and its YAML entry. For a batch, stage each tape's entry on its own (e.g. `git add -p data/mix_tapes.yaml`, or append and commit tapes one at a time), then push once at the end.
   - **Preview**: `hugo server` needs the PaperMod theme: run `git submodule update --init` first if `themes/PaperMod` is empty. CI pins the Hugo version in `.github/workflows/deploy.yml`; a much older or newer local Hugo may not build.
   - **Viewing from another machine**: `hugo server --bind 0.0.0.0 --baseURL http://HOSTNAME:1313/`. Without `--baseURL`, links and images point at `localhost` and look broken.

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
- **Back of the card**: when the writer runs out of room, the back of the J-card has its own A and B blocks. Those tracks continue the same sides, after the front's tracks. A line can also wrap across the fold: a title at the bottom of the front with no artist may have its artist at the top of the back's B block (id 15: `Knockin' On Heaven's Door` / `Guns N' Roses`).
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
- `static/images/mix-tapes/15/liner.jpg` → id 15: two-sided liner stitched side by side (front left, back right); the back adds tracks to both sides, and one artist wraps from the front's last line onto the back.
