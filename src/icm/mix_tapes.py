import re
import unicodedata
from difflib import SequenceMatcher
from logging import getLogger

from dotenv import load_dotenv
from spotipy.exceptions import SpotifyException

load_dotenv()
from icm.spotify import spotify_auth

LOG = getLogger(__name__)

# Below this combined title/artist similarity a search hit is treated as "no match".
MIN_MATCH_SCORE = 0.5
# Title and artist must each also be this close on their own, so a hit with the right artist but
# the wrong song (or the right song by someone else) is reported as a miss instead.
MIN_TITLE_SCORE = 0.7
MIN_ARTIST_SCORE = 0.6
# Sound-alike and backing-track releases that credit or name the original artist.
KARAOKE_RE = re.compile(
    r"karaoke|in the style of|made popular by|originally performed by|backing (?:version|track)",
    re.IGNORECASE,
)


def _norm(s: str) -> str:
    s = s.lower().replace("&", "and")
    return " ".join("".join(c for c in s if c.isalnum() or c.isspace()).split())


def _clean_title(name: str) -> str:
    # Drop Spotify decorations: "Song - 2008 Remaster", "Song (Live)", "Song [Remastered]".
    name = re.sub(r"\s*[(\[].*?[)\]]", "", name)
    return name.split(" - ")[0]


def _similarity(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    # Spotify titles often carry suffixes like "- Remastered 2011", and the card often shortens
    # titles ("Better Start" for "Baby, Better Start Turnin' Em Down"): a prefix or whole-word hit is a full match.
    if b.startswith(a) or a.startswith(b) or f" {a} " in f" {b} " or f" {b} " in f" {a} ":
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def _title_score(item: dict, title: str) -> float:
    return max(_similarity(title, item["name"]), _similarity(title, _clean_title(item["name"])))


def _is_imitation(item: dict) -> bool:
    text = " ".join([item["name"], item.get("album", {}).get("name", "")] + [a["name"] for a in item["artists"]])
    return bool(KARAOKE_RE.search(text))


def _fold(s: str) -> str:
    # "Gábor Szabó" -> "gabor szabo"
    return _norm("".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)))


def _surname_in_credit(item: dict, artist: str) -> bool:
    # Close enough to allow the card's misspellings ("Stevie Ray Vaughn"), not a different name ("Grean").
    words = _fold(artist).split()
    credit = _fold(" ".join(a["name"] for a in item["artists"])).split()
    return bool(words) and any(SequenceMatcher(None, words[-1], w).ratio() >= 0.8 for w in credit)


def _score(item: dict, title: str, artist: str) -> float:
    # A karaoke artist like "Karaoke - Larry Stewart" contains the real artist's name, so it
    # would otherwise pass the whole-word artist match.
    if _is_imitation(item):
        return 0.0
    title_score = _title_score(item, title)
    artist_score = max((_similarity(artist, a["name"]) for a in item["artists"]), default=0.0)
    # Handwritten credits like "Townshend & Lane" list several artists; compare against all of them too.
    artist_score = max(artist_score, _similarity(artist, ", ".join(a["name"] for a in item["artists"])))
    # A fuzzy artist match can pass on a shared first name alone ("Charles Gross" vs "Charles Brown",
    # "David Lindley" vs "David J"), so below a full match the card's last name must be in the credit.
    if artist_score < 1.0 and not _surname_in_credit(item, artist):
        return 0.0
    if title_score < MIN_TITLE_SCORE or artist_score < MIN_ARTIST_SCORE:
        return 0.0
    return 0.6 * title_score + 0.4 * artist_score


def _credit_closeness(item: dict, artist: str) -> float:
    # Tie-break between equal scores: the whole-word artist match gives "Wyclef Jean, The Neville
    # Brothers" the same 1.0 as "The Neville Brothers", so prefer the credit closest to the card's.
    return SequenceMatcher(None, _norm(artist), _norm(", ".join(a["name"] for a in item["artists"]))).ratio()


class MixTapeBuilder:

    def __init__(self):
        self.sp = spotify_auth()
        self._user_id = None
        self.misses: dict[str, list[str]] = {}
        self.failures: list[str] = []

    @property
    def user_id(self) -> str:
        # Looked up lazily so dry runs and --refresh don't need the extra API call.
        if self._user_id is None:
            self._user_id = self.sp.me()["id"]
        return self._user_id
        self.misses: dict[str, list[str]] = {}

    def _search(self, query: str) -> list[dict]:
        results = self.sp.search(query, type="track", market="US", limit=10)
        return (results or {}).get("tracks", {}).get("items") or []

    def _find_spotify_track(self, title, artist):
        LOG.info(f"Searching for {title} -- {artist}")
        best, best_score, best_closeness = None, 0.0, 0.0
        for query in (f"track:{title} artist:{artist}", f"{title} {artist}"):
            for item in self._search(query):
                score = _score(item, title, artist)
                if score == 0.0:
                    continue
                closeness = _credit_closeness(item, artist)
                if (score, closeness) > (best_score, best_closeness):
                    best, best_score, best_closeness = item, score, closeness
            if best_score >= 0.9:
                break

        if best is None or best_score < MIN_MATCH_SCORE:
            LOG.warning(f"No good match for {title} -- {artist} (best score {best_score:.2f})")
            return None

        artists_str = ", ".join(a["name"] for a in best["artists"])
        LOG.info(f"Found track: {best['name']} -- {artists_str} <id:{best['id']}> (score {best_score:.2f})")
        return best["id"]

    def _process_track(self, track, tape: dict):
        track_tuple = track.split("--")
        title = track_tuple[0].strip()
        artist = tape.get("artist") or track_tuple[1].strip()
        return self._find_spotify_track(title, artist)

    def _process_mix_tape(self, tape, min_hit_rate, dryrun, refresh=False):
        LOG.info("Processing mix tape {id}: {title}".format(**tape))
        tracks = tape["side_a"] + tape["side_b"]
        results = [(track, self._process_track(track, tape)) for track in tracks]
        spotify_tracks = [track_id for _, track_id in results if track_id]
        misses = [track for track, track_id in results if not track_id]
        if misses:
            self.misses["ICM-{id} {title}".format(**tape)] = misses

        if len(spotify_tracks) < len(tracks) * min_hit_rate:
            LOG.warning(
                f"Aborting playlist creation because only {len(spotify_tracks)} of {len(tracks)} tracks found"
            )
            return

        new_playlist_name = "{title} - ICM-{id}".format(**tape)

        if refresh:
            playlist_id = tape["spotify_playlist"]
            owner = self.sp.playlist(playlist_id, fields="owner(id)")["owner"]["id"]
            if owner != self.user_id:
                LOG.error(
                    f"Can't refresh playlist {playlist_id}: it belongs to Spotify user '{owner}', "
                    f"but you are logged in as '{self.user_id}'"
                )
                self.failures.append(f"ICM-{tape['id']}: playlist owned by '{owner}'")
                return
            if dryrun:
                LOG.info(
                    f"Would refresh playlist {playlist_id} as '{new_playlist_name}' with {len(spotify_tracks)} tracks"
                )
            else:
                self.sp.playlist_change_details(playlist_id, name=new_playlist_name)
                self.sp.playlist_replace_items(playlist_id, spotify_tracks)
                LOG.info(f"Refreshed playlist '{new_playlist_name}' with {len(spotify_tracks)} tracks")
        elif dryrun:
            LOG.info(f"Would create playlist '{new_playlist_name}' with {len(spotify_tracks)} tracks")
        else:
            playlist = self.sp.user_playlist_create(self.user_id, name=new_playlist_name)
            if playlist and "id" in playlist:
                self.sp.playlist_add_items(playlist["id"], spotify_tracks)
                tape["spotify_playlist"] = playlist["id"]
                LOG.info(f"Created playlist '{new_playlist_name}' with {len(spotify_tracks)} tracks")
            else:
                LOG.error(f"Failed to create playlist '{new_playlist_name}' for user {self.user_id}")

    def process_tape_list(self, tape_list, min_hit_rate, dryrun, refresh=False):
        for tape in tape_list:
            do_refresh = bool(refresh and tape.get("spotify_playlist"))
            if not do_refresh and "spotify_playlist" in tape:
                LOG.info(
                    "Skipping mix tape {id}: {title} (already has playlist {spotify_playlist})".format(**tape)
                )
                continue
            try:
                self._process_mix_tape(tape, min_hit_rate, dryrun, refresh=do_refresh)
            except SpotifyException as e:
                LOG.error(f"Spotify error on ICM-{tape['id']}: {e.http_status} {e.msg}")
                self.failures.append(f"ICM-{tape['id']}: Spotify error {e.http_status}")
        self._report_misses()
        if self.failures:
            LOG.error("Failed tapes:\n" + "\n".join(f"  - {f}" for f in self.failures))

    def _report_misses(self):
        if not self.misses:
            LOG.info("All tracks matched.")
            return
        lines = ["Unmatched tracks:"]
        for tape, tracks in self.misses.items():
            lines.append(f"  {tape}")
            lines.extend(f"    - {t}" for t in tracks)
        LOG.warning("\n".join(lines))
