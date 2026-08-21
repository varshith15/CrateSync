"""Crate-dig pipeline: seeds → Beatport-charts expansion → BPM filter → scored CSV.

How similarity works:
  For each seed track, we look it up on Beatport, then fetch its track page and
  pull the list of DJ-curated charts that include this track. We follow each chart
  and harvest its other tracks; a candidate's score is the number of distinct
  (seed, chart) pairs that surfaced it. This is co-occurrence-by-curator — the
  same signal as "tracks DJs play together," scoped to Beatport's catalog.

  Beatport also gives us BPM, key, label, and genre on every seed match, so we
  compute the seed-set's median BPM and filter candidates to ± `bpm_window` of it.
  When fewer than half the seeds match on Beatport, BPM filtering is skipped.

Why not 1001tracklists co-occurrence: 1001tl is fully JS-rendered now (search and
tracklist pages both return JS stubs without rendered content). Beatport charts
give an equivalent SSR-friendly signal.
"""

import csv
import hashlib
import json
import math
import re
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from cratesync.models import Track
from cratesync.tracklist_extractor import ExtractedTracklist


DEFAULT_SCORE_THRESHOLD = 2
DEFAULT_BPM_WINDOW = 3
DEFAULT_CHARTS_PER_SEED = 5

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BP_CACHE = REPO_ROOT / "output" / "cache" / "beatport"
DEFAULT_CRATE_OUT = REPO_ROOT / "output" / "crates"

BEATPORT_CACHE_TTL_DAYS = 7
BEATPORT_BASE = "https://www.beatport.com"
BEATPORT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


# ---------- Beatport lookup ----------


@dataclass
class BeatportTrackInfo:
    title: str
    artist: str
    track_id: int
    bpm: Optional[int] = None
    key: Optional[str] = None
    genre: Optional[str] = None
    label_id: Optional[int] = None
    label_name: Optional[str] = None


@dataclass
class BeatportChart:
    chart_id: int
    name: str
    slug: str
    curator: Optional[str] = None
    track_count: Optional[int] = None


class BeatportLookup:
    """Beatport search + track-page-charts scraper."""

    def __init__(self, cache_dir: Path = DEFAULT_BP_CACHE, verbose: bool = True):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": BEATPORT_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })

    # --- HTTP + cache ---

    def _cache_path(self, url: str) -> Path:
        h = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{h}.html"

    def _cache_meta_path(self, url: str) -> Path:
        return self._cache_path(url).with_suffix(".meta.json")

    def _get(self, url: str) -> Optional[str]:
        path = self._cache_path(url)
        meta_path = self._cache_meta_path(url)
        if path.exists() and meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text())
                age_days = (time.time() - meta.get("fetched_at", 0)) / 86400
                if age_days <= BEATPORT_CACHE_TTL_DAYS:
                    return path.read_text(encoding="utf-8", errors="replace")
            except json.JSONDecodeError:
                pass

        try:
            if self.verbose:
                print(f"[beatport] GET {url}")
            resp = self.session.get(url, timeout=30)
            if resp.status_code != 200:
                if self.verbose:
                    print(f"[beatport] {resp.status_code} for {url}")
                return None
            html = resp.text
            path.write_text(html, encoding="utf-8")
            meta_path.write_text(json.dumps({"url": url, "fetched_at": time.time()}))
            time.sleep(1.5)
            return html
        except requests.RequestException as e:
            if self.verbose:
                print(f"[beatport] error: {e}")
            return None

    # --- API ---

    def lookup_track(self, artist: str, title: str) -> Optional[BeatportTrackInfo]:
        """Search Beatport for a track; return BPM/key/label/track_id if found."""
        query = re.sub(r"[^\w\s]", " ", f"{artist} {title}")
        query = " ".join(query.split())
        if not query:
            return None
        url = f"{BEATPORT_BASE}/search?q={quote_plus(query)}"
        html = self._get(url)
        if not html:
            return None
        data = _next_data(html)
        if not data:
            return None

        for q in _queries(data):
            sd = q.get("state", {}).get("data") or {}
            if not isinstance(sd, dict):
                continue
            tracks_section = sd.get("tracks")
            if not isinstance(tracks_section, dict):
                continue
            results = tracks_section.get("data") or []
            if not results:
                continue
            td = _best_search_match(results, artist, title)
            if td is None:
                continue
            return _info_from_beatport(td)
        return None

    def get_track_charts(self, track_info: BeatportTrackInfo, limit: int = DEFAULT_CHARTS_PER_SEED) -> List[BeatportChart]:
        """Fetch Beatport's track page and return DJ charts that include this track."""
        slug = _slugify(track_info.title)
        url = f"{BEATPORT_BASE}/track/{slug or 'x'}/{track_info.track_id}"
        html = self._get(url)
        if not html:
            return []
        data = _next_data(html)
        if not data:
            return []
        charts: List[BeatportChart] = []
        for q in _queries(data):
            qk = q.get("queryKey", [])
            if not (qk and isinstance(qk[0], str) and qk[0].endswith("-charts")):
                continue
            sd = q.get("state", {}).get("data") or {}
            for c in (sd.get("results") or [])[:limit]:
                cid = c.get("id")
                slug_v = c.get("slug")
                if not cid or not slug_v:
                    continue
                curator = None
                person = c.get("person") or {}
                if isinstance(person, dict):
                    curator = person.get("owner_name")
                if not curator:
                    artist_field = c.get("artist") or {}
                    if isinstance(artist_field, dict):
                        curator = artist_field.get("name")
                charts.append(BeatportChart(
                    chart_id=cid,
                    name=c.get("name") or "",
                    slug=slug_v,
                    curator=curator,
                    track_count=c.get("track_count"),
                ))
        return charts

    def get_chart_tracks(self, chart: BeatportChart) -> List[Track]:
        """Fetch a chart page and return its tracklist."""
        url = f"{BEATPORT_BASE}/chart/{chart.slug}/{chart.chart_id}"
        html = self._get(url)
        if not html:
            return []
        data = _next_data(html)
        if not data:
            return []
        tracks: List[Track] = []
        seen: set = set()
        for q in _queries(data):
            sd = q.get("state", {}).get("data") or {}
            if not isinstance(sd, dict):
                continue
            results = sd.get("results") or sd.get("data") or []
            if not isinstance(results, list) or not results:
                continue
            for td in results:
                if not isinstance(td, dict):
                    continue
                t = _track_from_beatport_dict(td)
                if t is None:
                    continue
                k = (_norm(t.artist), _norm(t.title))
                if k in seen:
                    continue
                seen.add(k)
                tracks.append(t)
            if tracks:
                return tracks
        return tracks


# ---------- Pipeline ----------


@dataclass
class Candidate:
    track: Track
    # number of distinct (seed, chart) pairs that surfaced this candidate
    co_occurrences: int = 0
    # which charts (by name) surfaced this candidate, for explanation in CSV
    surfacing_charts: List[str] = field(default_factory=list)
    seed_sources: List[str] = field(default_factory=list)
    bpm: Optional[int] = None
    key: Optional[str] = None

    @property
    def score(self) -> int:
        return self.co_occurrences


@dataclass
class CrateDigResult:
    seeds: List[Track]
    candidates: List[Candidate]
    bpm_window: Optional[Tuple[int, int]]
    set_name: str
    csv_path: Optional[Path] = None


class CrateDigger:
    def __init__(
        self,
        beatport: Optional[BeatportLookup] = None,
        score_threshold: int = DEFAULT_SCORE_THRESHOLD,
        bpm_window: int = DEFAULT_BPM_WINDOW,
        charts_per_seed: int = DEFAULT_CHARTS_PER_SEED,
        verbose: bool = True,
        # legacy kwargs kept so older CLI invocations don't break
        **_unused,
    ):
        self.beatport = beatport or BeatportLookup(verbose=verbose)
        self.threshold = score_threshold
        self.bpm_window = bpm_window
        self.charts_per_seed = charts_per_seed
        self.verbose = verbose

    def dig(self, extracted: ExtractedTracklist) -> CrateDigResult:
        seeds = extracted.tracks
        if not seeds:
            raise ValueError("no seed tracks")

        if self.verbose:
            print(f"\n[dig] seeds: {len(seeds)} from {extracted.source} ({extracted.set_name})")

        # 1. Look up each seed → Beatport info
        seed_bp_info: Dict[Tuple[str, str], BeatportTrackInfo] = {}
        for seed in seeds:
            info = self.beatport.lookup_track(seed.artist, seed.title)
            if info:
                seed_bp_info[(_norm(seed.artist), _norm(seed.title))] = info
                if self.verbose:
                    print(f"[dig] seed matched: {seed.artist} - {seed.title} "
                          f"(bpm={info.bpm}, key={info.key}, label={info.label_name})")
            else:
                if self.verbose:
                    print(f"[dig] seed not on Beatport: {seed.artist} - {seed.title}")

        bpm_window = self._compute_bpm_window(list(seed_bp_info.values()), seeds)
        if self.verbose:
            if bpm_window:
                print(f"[dig] BPM window: {bpm_window[0]}–{bpm_window[1]} "
                      f"(from {len(seed_bp_info)}/{len(seeds)} seed matches)")
            else:
                print(f"[dig] BPM filter skipped — only {len(seed_bp_info)}/{len(seeds)} seeds matched Beatport")

        seed_keys = {(_norm(s.artist), _norm(s.title)) for s in seeds}
        candidates: Dict[Tuple[str, str], Candidate] = {}

        # 2. For each seed: fetch its track page → charts → chart tracks
        for seed_key, info in seed_bp_info.items():
            charts = self.beatport.get_track_charts(info, limit=self.charts_per_seed)
            if self.verbose:
                print(f"[dig] {info.artist} - {info.title}: {len(charts)} charts")
            seed_str = f"{info.artist} - {info.title}"
            for chart in charts:
                chart_tracks = self.beatport.get_chart_tracks(chart)
                if self.verbose:
                    print(f"[dig]   chart '{chart.name}' (curator={chart.curator}): "
                          f"{len(chart_tracks)} tracks")
                for t in chart_tracks:
                    k = (_norm(t.artist), _norm(t.title))
                    if k in seed_keys:
                        continue
                    c = candidates.get(k)
                    if c is None:
                        c = Candidate(track=t)
                        candidates[k] = c
                    c.co_occurrences += 1
                    chart_label = chart.name or chart.slug
                    if chart_label not in c.surfacing_charts:
                        c.surfacing_charts.append(chart_label)
                    if seed_str not in c.seed_sources:
                        c.seed_sources.append(seed_str)
                    if c.bpm is None and getattr(t, "bpm", None):
                        c.bpm = t.bpm
                    if c.key is None and getattr(t, "key", None):
                        c.key = t.key

        # 3. Filter
        filtered = [c for c in candidates.values() if self._passes_filter(c, bpm_window)]

        # 4. Score gate, sort
        scored = [c for c in filtered if c.score >= self.threshold]
        scored.sort(key=lambda c: (-c.score, c.track.artist.lower(), c.track.title.lower()))

        if self.verbose:
            print(f"[dig] candidates: {len(candidates)} → {len(filtered)} after BPM filter → "
                  f"{len(scored)} ≥ threshold {self.threshold}")

        return CrateDigResult(
            seeds=seeds,
            candidates=scored,
            bpm_window=bpm_window,
            set_name=extracted.set_name,
        )

    def _compute_bpm_window(
        self,
        infos: List[BeatportTrackInfo],
        seeds: List[Track],
    ) -> Optional[Tuple[int, int]]:
        bpms = [i.bpm for i in infos if i.bpm]
        if len(bpms) < math.ceil(len(seeds) * 0.5):
            return None
        median = int(statistics.median(bpms))
        return (median - self.bpm_window, median + self.bpm_window)

    def _passes_filter(self, c: Candidate, bpm_window: Optional[Tuple[int, int]]) -> bool:
        if bpm_window and c.bpm is not None:
            lo, hi = bpm_window
            if not (lo <= c.bpm <= hi):
                return False
        return True


# ---------- CSV ----------


def write_crate_csv(
    result: CrateDigResult,
    out_dir: Path = DEFAULT_CRATE_OUT,
) -> Path:
    """Write the crate CSV.

    Seed tracks (the actual songs from the source set) are written first with
    `kind=SEED`, followed by similarity candidates with `kind=CANDIDATE`. Both
    are intended to be downloaded — seeds are the source-of-truth playlist.
    """
    out_dir = Path(out_dir)
    if not out_dir.is_absolute():
        out_dir = (REPO_ROOT / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(result.set_name) or "crate"
    path = out_dir / f"{slug}.csv"

    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "artist", "title", "score", "bpm", "key", "surfacing_charts", "seed_tracks"])
        for s in result.seeds:
            w.writerow([
                "SEED",
                s.artist,
                s.title,
                "",
                getattr(s, "bpm", "") or "",
                getattr(s, "key", "") or "",
                "",
                "",
            ])
        for c in result.candidates:
            w.writerow([
                "CANDIDATE",
                c.track.artist,
                c.track.title,
                c.score,
                c.bpm if c.bpm is not None else "",
                c.key or "",
                "; ".join(c.surfacing_charts[:3]),
                "; ".join(c.seed_sources[:3]),
            ])
    result.csv_path = path
    return path


# ---------- Utils ----------


def _norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def _slugify(s: str) -> str:
    s = _norm(s)
    return re.sub(r"\s+", "-", s)[:80]


def _safe_int(v) -> Optional[int]:
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _next_data(html: str) -> Optional[dict]:
    soup = BeautifulSoup(html, "html.parser")
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        return None
    try:
        return json.loads(tag.string)
    except json.JSONDecodeError:
        return None


def _queries(data: dict):
    try:
        return data["props"]["pageProps"]["dehydratedState"]["queries"]
    except (KeyError, TypeError):
        return []


def _info_from_beatport(td: dict) -> Optional[BeatportTrackInfo]:
    name = td.get("track_name") or td.get("name")
    artists = td.get("artists") or []
    artist_names = [a.get("artist_name") or a.get("name") for a in artists if isinstance(a, dict)]
    artist_names = [a for a in artist_names if a]
    track_id = _safe_int(td.get("track_id") or td.get("id"))
    if not name or not artist_names or not track_id:
        return None
    label = td.get("label") if isinstance(td.get("label"), dict) else None
    genre_section = td.get("genre")
    if isinstance(genre_section, list) and genre_section:
        first_genre = genre_section[0]
        genre = first_genre.get("genre_name") if isinstance(first_genre, dict) else None
    elif isinstance(genre_section, dict):
        genre = genre_section.get("genre_name") or genre_section.get("name")
    else:
        genre = None
    return BeatportTrackInfo(
        title=name,
        artist=", ".join(artist_names),
        track_id=track_id,
        bpm=_safe_int(td.get("bpm")),
        key=td.get("key_name"),
        genre=genre,
        label_id=label.get("label_id") if label else None,
        label_name=label.get("label_name") if label else None,
    )


def _track_from_beatport_dict(td: dict) -> Optional[Track]:
    name = td.get("track_name") or td.get("name")
    if not name:
        return None
    artists = td.get("artists") or []
    artist_names = [a.get("artist_name") or a.get("name") for a in artists if isinstance(a, dict)]
    artist_names = [a for a in artist_names if a]
    if not artist_names:
        return None
    mix = td.get("mix_name")
    title = name
    if mix and mix not in ("Original Mix", "Original Version"):
        title = f"{name} ({mix})"
    return Track(
        title=title,
        artist=", ".join(artist_names),
        source="beatport-chart",
        bpm=_safe_int(td.get("bpm")),
        key=td.get("key_name"),
    )


def _best_search_match(results: List[dict], artist: str, title: str) -> Optional[dict]:
    """Pick the best result from a Beatport search — exact title match wins, else first."""
    norm_a = _norm(artist)
    norm_t = _norm(title)
    # Exact title + artist substring match
    for td in results:
        td_title = _norm(td.get("track_name") or td.get("name") or "")
        td_artists = " ".join(
            a.get("artist_name") or a.get("name") or "" for a in (td.get("artists") or []) if isinstance(a, dict)
        )
        td_artists = _norm(td_artists)
        if td_title == norm_t and norm_a and norm_a in td_artists:
            return td
    # Title contains
    for td in results:
        td_title = _norm(td.get("track_name") or td.get("name") or "")
        if norm_t in td_title or td_title in norm_t:
            return td
    return results[0] if results else None
