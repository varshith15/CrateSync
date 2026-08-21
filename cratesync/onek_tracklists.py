"""1001tracklists.com scraper.

Respects robots.txt: 8s delay between requests, browser User-Agent, exp backoff on
429/503, and a per-run request budget. Skips paths disallowed in robots.txt
(/js/, /user/, /action/, /projects/).

Used by:
- tracklist_extractor: find a YouTube set's tracklist
- crate_dig: find co-played tracks across sets containing seed tracks
"""

import hashlib
import json
import random
import re
import time
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from cratesync.models import Track


BASE_URL = "https://www.1001tracklists.com"
DISALLOWED_PREFIXES = ("/js/", "/user/", "/action/", "/projects/")
CRAWL_DELAY_S = 8
REQUEST_BUDGET = 200
CACHE_TTL_DAYS = 30

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ONEK_CACHE = REPO_ROOT / "output" / "cache" / "1001tl"

# Realistic browser UA; we identify as a normal client at low volume.
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class OneKBudgetExceeded(RuntimeError):
    """Raised when the per-run request budget is exhausted."""


class OneKClient:
    """Polite scraper for 1001tracklists.com."""

    def __init__(self, cache_dir: Path = DEFAULT_ONEK_CACHE, verbose: bool = True):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose

        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })

        self._last_request_at: float = 0.0
        self._request_count: int = 0

    # ---------- HTTP / caching ----------

    def _cache_path(self, url: str) -> Path:
        h = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{h}.html"

    def _cache_meta_path(self, url: str) -> Path:
        return self._cache_path(url).with_suffix(".meta.json")

    def _read_cache(self, url: str) -> Optional[str]:
        path = self._cache_path(url)
        meta_path = self._cache_meta_path(url)
        if not path.exists() or not meta_path.exists():
            return None
        try:
            meta = json.loads(meta_path.read_text())
        except json.JSONDecodeError:
            return None
        age_days = (time.time() - meta.get("fetched_at", 0)) / 86400
        if age_days > CACHE_TTL_DAYS:
            return None
        return path.read_text(encoding="utf-8", errors="replace")

    def _write_cache(self, url: str, html: str) -> None:
        self._cache_path(url).write_text(html, encoding="utf-8")
        self._cache_meta_path(url).write_text(json.dumps({
            "url": url,
            "fetched_at": time.time(),
        }))

    def get(self, url: str, allow_cache: bool = True) -> str:
        """Fetch a URL with caching, rate limiting, and backoff.

        Raises:
            OneKBudgetExceeded: per-run request budget hit.
            requests.HTTPError: non-2xx after retries.
        """
        parsed = urlparse(url)
        if parsed.netloc and "1001tracklists.com" in parsed.netloc:
            path = parsed.path or "/"
            if any(path.startswith(p) for p in DISALLOWED_PREFIXES):
                raise ValueError(f"Path disallowed by robots.txt: {path}")

        if allow_cache:
            cached = self._read_cache(url)
            if cached is not None:
                if self.verbose:
                    print(f"[1001tl] cache hit: {url}")
                return cached

        if self._request_count >= REQUEST_BUDGET:
            raise OneKBudgetExceeded(
                f"1001tracklists request budget ({REQUEST_BUDGET}/run) exceeded"
            )

        # Respect crawl-delay
        elapsed = time.time() - self._last_request_at
        if elapsed < CRAWL_DELAY_S:
            time.sleep(CRAWL_DELAY_S - elapsed)

        # Up to 4 attempts with exponential backoff on 429/503
        last_exc: Optional[Exception] = None
        for attempt in range(4):
            try:
                if self.verbose:
                    print(f"[1001tl] GET {url}")
                resp = self.session.get(url, timeout=30)
                self._last_request_at = time.time()
                self._request_count += 1

                if resp.status_code in (429, 503):
                    wait = (2 ** attempt) * CRAWL_DELAY_S + random.uniform(0, 2)
                    if self.verbose:
                        print(f"[1001tl] {resp.status_code}, backing off {wait:.1f}s")
                    time.sleep(wait)
                    continue

                resp.raise_for_status()
                html = resp.text
                self._write_cache(url, html)
                return html
            except requests.RequestException as e:
                last_exc = e
                wait = (2 ** attempt) * 2
                if self.verbose:
                    print(f"[1001tl] request error {e}, retrying in {wait}s")
                time.sleep(wait)

        raise requests.HTTPError(f"failed after retries: {last_exc}")

    # ---------- Lookups ----------

    @staticmethod
    def extract_youtube_video_id(url: str) -> Optional[str]:
        """Parse a YouTube video ID from any common URL form."""
        patterns = [
            r"youtu\.be/([A-Za-z0-9_-]{11})",
            r"youtube\.com/watch\?[^#]*v=([A-Za-z0-9_-]{11})",
            r"youtube\.com/embed/([A-Za-z0-9_-]{11})",
            r"youtube\.com/shorts/([A-Za-z0-9_-]{11})",
            r"youtube\.com/live/([A-Za-z0-9_-]{11})",
        ]
        for p in patterns:
            m = re.search(p, url)
            if m:
                return m.group(1)
        return None

    def find_set_by_youtube(self, youtube_url: str) -> Optional[str]:
        """Find a 1001tl tracklist URL for a YouTube set.

        Strategy: search by the video ID. 1001tl indexes YT links per-set; a
        set whose primary recording is this YT video will surface high in
        search results.
        """
        video_id = self.extract_youtube_video_id(youtube_url)
        if not video_id:
            return None
        return self._search_for_tracklist(video_id)

    def find_set_by_title(self, title: str) -> Optional[str]:
        """Fuzzy search by set title (e.g. the YouTube video title)."""
        # Trim noise that hurts matching: brackets, "[FREE DOWNLOAD]", emojis.
        cleaned = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", title)
        cleaned = re.sub(r"[^\w\s\-]", " ", cleaned)
        cleaned = " ".join(cleaned.split())
        if len(cleaned) < 5:
            return None
        return self._search_for_tracklist(cleaned)

    def _search_for_tracklist(self, query: str) -> Optional[str]:
        url = f"{BASE_URL}/search/result.php?main_search={quote_plus(query)}"
        try:
            html = self.get(url)
        except (requests.HTTPError, ValueError):
            return None

        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            if "/tracklist/" in href and href.endswith(".html"):
                return urljoin(BASE_URL, href)
        return None

    # ---------- Parsers ----------

    def get_tracklist(self, tracklist_url: str) -> List[Track]:
        """Scrape a 1001tl set page and return its tracklist."""
        html = self.get(tracklist_url)
        return self._parse_tracklist_html(html)

    def _parse_tracklist_html(self, html: str) -> List[Track]:
        soup = BeautifulSoup(html, "html.parser")
        tracks: List[Track] = []
        seen: set = set()

        # 1001tl marks each played track with meta itemprops on the track row.
        for meta in soup.select('meta[itemprop="name"]'):
            content = (meta.get("content") or "").strip()
            track = _parse_artist_title(content)
            if track is None:
                continue
            key = (track.artist.lower(), track.title.lower())
            if key in seen:
                continue
            seen.add(key)
            tracks.append(track)

        if tracks:
            return tracks

        # Fallback: scan visible "Artist - Title" lines from track row containers.
        for row in soup.select("div.tlpTog, div.tlpItem, div.bItm"):
            text = row.get_text(" ", strip=True)
            for line in re.split(r"\s{2,}|\n", text):
                track = _parse_artist_title(line)
                if track is None:
                    continue
                key = (track.artist.lower(), track.title.lower())
                if key in seen:
                    continue
                seen.add(key)
                tracks.append(track)

        return tracks

    def find_track_page(self, artist: str, title: str) -> Optional[str]:
        """Search for a track's page on 1001tl."""
        query = f"{artist} {title}"
        cleaned = re.sub(r"[^\w\s]", " ", query)
        cleaned = " ".join(cleaned.split())
        if len(cleaned) < 5:
            return None

        url = f"{BASE_URL}/search/result.php?main_search={quote_plus(cleaned)}"
        try:
            html = self.get(url)
        except (requests.HTTPError, ValueError):
            return None

        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            if "/track/" in href and "/index.html" in href:
                return urljoin(BASE_URL, href)
        return None

    def get_sets_containing_track(self, track_page_url: str, limit: int = 10) -> List[str]:
        """For a track page, return URLs of sets that played this track."""
        try:
            html = self.get(track_page_url)
        except (requests.HTTPError, ValueError):
            return []

        soup = BeautifulSoup(html, "html.parser")
        urls: List[str] = []
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            if "/tracklist/" in href and href.endswith(".html"):
                full = urljoin(BASE_URL, href)
                if full not in urls:
                    urls.append(full)
            if len(urls) >= limit:
                break
        return urls


def _parse_artist_title(text: str) -> Optional[Track]:
    """Parse 'Artist - Title' from a string. Returns None if it doesn't look like one."""
    if not text or len(text) > 120:
        return None
    text = text.strip()

    # Strip leading timestamp / index ("01.", "[00:12:34]", "1)")
    text = re.sub(r"^\s*\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*", "", text)
    text = re.sub(r"^\s*\d{1,3}[\.\)]\s*", "", text)

    if " - " not in text and " – " not in text:
        return None

    # Prefer en-dash if present, else hyphen
    sep = " – " if " – " in text else " - "
    artist, _, title = text.partition(sep)
    artist = artist.strip()
    title = title.strip()
    if not artist or not title:
        return None
    if len(artist) < 2 or len(title) < 2:
        return None
    # Track artists and titles are short — reject anything sentence-shaped
    if len(artist) > 60 or len(title) > 80:
        return None
    if len(artist.split()) > 7 or len(title.split()) > 10:
        return None
    # Reject lines that look like prose (sentence-ending punctuation, ellipsis, conjunctions)
    if re.search(r"[.!?]{2,}|\.\.\.", text):
        return None
    if re.search(r"\b(that|this|with|because|just|really|thought|sneaking|noticed?)\b", text.lower()):
        return None
    if artist.lower().startswith(("tracklist", "support", "follow", "subscribe", "thanks", "thank")):
        return None
    return Track(title=title, artist=artist, source="1001tracklists")
