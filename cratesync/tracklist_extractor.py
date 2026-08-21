"""Seed tracklist extraction from Spotify / Beatport / YouTube / arbitrary URLs.

For YouTube the waterfall is:
  1. 1001tracklists lookup by video ID
  2. 1001tracklists fuzzy search by video title
  3. yt-dlp description + comments parsing (regex)
  4. Manual stdin (user pastes tracklist)
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import List, Optional, Tuple

import requests

from cratesync.models import Track
from cratesync.onek_tracklists import OneKClient, _parse_artist_title


@dataclass
class ExtractedTracklist:
    """A set of seed tracks plus where they came from."""
    tracks: List[Track]
    source: str   # "spotify" | "beatport" | "1001tracklists" | "yt-description" | "manual"
    set_name: str
    set_url: str


class TracklistExtractor:
    def __init__(self, onek: Optional[OneKClient] = None, verbose: bool = True):
        self.onek = onek or OneKClient(verbose=verbose)
        self.verbose = verbose

    def extract(self, url: str) -> ExtractedTracklist:
        """Route by URL, fall back through the waterfall on YouTube."""
        if _is_spotify(url):
            return self._from_spotify(url)
        if _is_beatport(url):
            return self._from_beatport(url)
        if _is_youtube(url):
            return self._from_youtube(url)
        # Unknown URL — assume it's a 1001tl set URL directly, else fall to manual.
        if "1001tracklists.com" in url:
            return self._from_1001tl_url(url)
        return self._from_manual(url, hint=f"Unknown URL: {url}")

    # ---------- Spotify / Beatport ----------

    def _from_spotify(self, url: str) -> ExtractedTracklist:
        from cratesync.spotify_fetcher import SpotifyFetcher
        sp = SpotifyFetcher()
        playlist = sp.fetch_playlist(url)
        return ExtractedTracklist(
            tracks=playlist.tracks,
            source="spotify",
            set_name=playlist.name,
            set_url=url,
        )

    def _from_beatport(self, url: str) -> ExtractedTracklist:
        from cratesync.beatport_scraper import BeatportScraper
        bp = BeatportScraper()
        playlist = bp.fetch_playlist(url)
        return ExtractedTracklist(
            tracks=playlist.tracks,
            source="beatport",
            set_name=playlist.name,
            set_url=url,
        )

    # ---------- YouTube waterfall ----------

    def _from_youtube(self, url: str) -> ExtractedTracklist:
        # 1: YouTube's own auto-detected music ("In this video" / videoAttributeViewModel).
        # Highest confidence when present — these are real Content ID matches.
        if self.verbose:
            print(f"[seeds] checking YouTube music detection: {url}")
        yt_music_tracks, yt_title = _fetch_yt_music_detection(url, verbose=self.verbose)
        if yt_music_tracks:
            if self.verbose:
                print(f"[seeds] YouTube detected {len(yt_music_tracks)} tracks in the video")
            return ExtractedTracklist(
                tracks=yt_music_tracks,
                source="yt-music-detection",
                set_name=yt_title or url,
                set_url=url,
            )

        # 2: 1001tracklists by YT video ID. (Note: 1001tl is JS-rendered so this rarely
        # works without a headless browser, but cheap to attempt.)
        if self.verbose:
            print(f"[seeds] trying 1001tracklists by YT URL: {url}")
        set_url = self.onek.find_set_by_youtube(url)
        if set_url:
            tracks = self.onek.get_tracklist(set_url)
            if tracks:
                if self.verbose:
                    print(f"[seeds] 1001tl matched ({len(tracks)} tracks): {set_url}")
                return ExtractedTracklist(
                    tracks=tracks,
                    source="1001tracklists",
                    set_name=_slug_from_1001tl_url(set_url),
                    set_url=set_url,
                )

        # We'll need the YT title for fuzzy search and for the set_name in later fallbacks.
        meta = _fetch_youtube_meta(url, verbose=self.verbose)
        yt_title = (meta or {}).get("title") or yt_title or ""

        # 3: 1001tl fuzzy by title
        if yt_title:
            if self.verbose:
                print(f"[seeds] trying 1001tl by title: {yt_title!r}")
            set_url = self.onek.find_set_by_title(yt_title)
            if set_url:
                tracks = self.onek.get_tracklist(set_url)
                if tracks:
                    if self.verbose:
                        print(f"[seeds] 1001tl fuzzy matched ({len(tracks)} tracks): {set_url}")
                    return ExtractedTracklist(
                        tracks=tracks,
                        source="1001tracklists",
                        set_name=yt_title,
                        set_url=set_url,
                    )

        # 4: yt-dlp description / comments parsing
        if meta:
            tracks = _extract_tracks_from_yt_meta(meta)
            if tracks:
                if self.verbose:
                    print(f"[seeds] parsed {len(tracks)} tracks from YT description/comments")
                return ExtractedTracklist(
                    tracks=tracks,
                    source="yt-description",
                    set_name=yt_title or url,
                    set_url=url,
                )

        # 5: manual
        return self._from_manual(url, hint=f"YouTube set: {yt_title or url}")

    def _from_1001tl_url(self, url: str) -> ExtractedTracklist:
        tracks = self.onek.get_tracklist(url)
        if not tracks:
            return self._from_manual(url, hint=f"1001tracklists set: {url}")
        return ExtractedTracklist(
            tracks=tracks,
            source="1001tracklists",
            set_name=_slug_from_1001tl_url(url),
            set_url=url,
        )

    # ---------- Manual stdin ----------

    def _from_manual(self, url: str, hint: str) -> ExtractedTracklist:
        print(
            f"\nCould not auto-extract a tracklist for: {hint}\n"
            f"Paste it below, one 'Artist - Title' per line. "
            f"Blank line to finish:\n"
        )
        sys.stdout.flush()
        lines: List[str] = []
        for raw in sys.stdin:
            line = raw.rstrip("\n").strip()
            if not line:
                break
            lines.append(line)

        tracks: List[Track] = []
        seen: set = set()
        for line in lines:
            t = _parse_artist_title(line)
            if t is None:
                if self.verbose:
                    print(f"[manual] skipped (not Artist - Title): {line!r}")
                continue
            key = (t.artist.lower(), t.title.lower())
            if key in seen:
                continue
            seen.add(key)
            tracks.append(t)

        if not tracks:
            raise RuntimeError("No usable tracks pasted. Aborting.")

        return ExtractedTracklist(
            tracks=tracks,
            source="manual",
            set_name=hint,
            set_url=url,
        )


# ---------- Helpers ----------


def _is_spotify(url: str) -> bool:
    return "open.spotify.com" in url or url.startswith("spotify:")


def _is_beatport(url: str) -> bool:
    return "beatport.com" in url


def _is_youtube(url: str) -> bool:
    return "youtube.com" in url or "youtu.be" in url


def _slug_from_1001tl_url(url: str) -> str:
    m = re.search(r"/tracklist/[^/]+/([^/]+)\.html", url)
    if m:
        return m.group(1).replace("-", " ")
    return url


def _fetch_yt_music_detection(url: str, verbose: bool = True) -> Tuple[List[Track], Optional[str]]:
    """Pull YouTube's auto-detected music ("In this video" panel).

    The data lives in `ytInitialData.engagementPanels[...]` as `videoAttributeViewModel`
    entries with `title` (track name) and `subtitle` (artist). Returns (tracks, video_title).
    """
    try:
        r = requests.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=30,
        )
        if r.status_code != 200:
            if verbose:
                print(f"[seeds] YT page returned {r.status_code}")
            return [], None
    except requests.RequestException as e:
        if verbose:
            print(f"[seeds] YT fetch error: {e}")
        return [], None

    m = re.search(r"var ytInitialData = (\{.+?\});</script>", r.text)
    if not m:
        if verbose:
            print("[seeds] ytInitialData not found in page")
        return [], None
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return [], None

    video_title: Optional[str] = None
    title_match = re.search(r'"title":"((?:[^"\\]|\\.)*)","viewCount"', r.text)
    if title_match:
        video_title = bytes(title_match.group(1), "utf-8").decode("unicode_escape")

    tracks: List[Track] = []
    seen: set = set()

    def walk(node):
        if isinstance(node, dict):
            if "videoAttributeViewModel" in node:
                va = node["videoAttributeViewModel"]
                title = (va.get("title") or "").strip()
                subtitle = (va.get("subtitle") or "").strip()
                if title and subtitle:
                    # Strip "(Original Mix)" / "(Original Version)" boilerplate
                    title_clean = re.sub(r"\s*\((Original Mix|Original Version)\)\s*$", "", title)
                    key = (subtitle.lower(), title_clean.lower())
                    if key not in seen:
                        seen.add(key)
                        tracks.append(Track(
                            title=title_clean,
                            artist=subtitle,
                            source="yt-music-detection",
                        ))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return tracks, video_title


def _fetch_youtube_meta(url: str, verbose: bool = True) -> Optional[dict]:
    """Use yt-dlp to fetch video metadata (title, description, top comments)."""
    try:
        import yt_dlp  # noqa: F401
    except ImportError:
        if verbose:
            print("[seeds] yt-dlp not installed; skipping description fallback")
            print("        install with: pip install yt-dlp")
        return None

    try:
        # Use the CLI form to avoid in-process state issues
        result = subprocess.run(
            [
                sys.executable, "-m", "yt_dlp",
                "--dump-json",
                "--no-warnings",
                "--skip-download",
                "--write-comments",
                "--get-comments",
                "--extractor-args", "youtube:max_comments=100",
                url,
            ],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            # Retry without comments — often the rate-limited part
            result = subprocess.run(
                [sys.executable, "-m", "yt_dlp", "--dump-json",
                 "--no-warnings", "--skip-download", url],
                capture_output=True, text=True, timeout=60,
            )
            if result.returncode != 0:
                if verbose:
                    print(f"[seeds] yt-dlp failed: {result.stderr[:200]}")
                return None
        import json
        return json.loads(result.stdout)
    except (subprocess.TimeoutExpired, ValueError) as e:
        if verbose:
            print(f"[seeds] yt-dlp error: {e}")
        return None


def _extract_tracks_from_yt_meta(meta: dict) -> List[Track]:
    """Pull Artist - Title lines from description and (if available) top comments."""
    candidates: List[str] = []

    desc = meta.get("description") or ""
    candidates.extend(desc.splitlines())

    # yt-dlp puts comments here when --get-comments is requested
    for c in meta.get("comments") or []:
        text = c.get("text") or ""
        if not text:
            continue
        # Heavily favor long comments (tracklist comments tend to be long)
        if len(text) < 100:
            continue
        candidates.extend(text.splitlines())

    tracks: List[Track] = []
    seen: set = set()
    for line in candidates:
        t = _parse_artist_title(line)
        if t is None:
            continue
        key = (t.artist.lower(), t.title.lower())
        if key in seen:
            continue
        seen.add(key)
        tracks.append(t)

    return tracks
