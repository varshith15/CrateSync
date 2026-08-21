---
name: crate-dig
description: Given a DJ set URL (YouTube, Spotify playlist, Beatport playlist, or 1001tracklists set), extract the seed tracklist, expand it into a vibe-matched candidate pool via 1001tracklists co-occurrence + Beatport "similar tracks", filter by BPM, and produce a ranked CSV. Optionally download the whole crate via Soulseek. Use this when the user wants "tracks like this set" / "songs that go together with these" / wants to crate-dig from a reference set. For "just download exactly these tracks", use download-music instead.
---

# crate-dig

`cratesync dig <URL>` — turn a single reference set into a vibe-matched crate of similar tracks, ready to load into Rekordbox.

## When to invoke

Use this skill when the user provides a *set* (not just a track list to download) and wants you to **find more like it**. Common framings:

- "I just heard this YouTube set and want similar tracks to dig through"
- "Build me a crate from this Beatport playlist"
- "Find tracks that play in the same vibe as this 1001tracklists set"
- "I want stuff that goes with these"

If the user instead says "download this playlist" with a clear track list intent (not exploratory), use `download-music`.

## Input URLs supported

| URL type | Seed source |
|---|---|
| `youtube.com/watch?v=…`, `youtu.be/…`, shorts/live | Waterfall: 1001tl by video ID → 1001tl by title → yt-dlp description/comments → manual stdin |
| `open.spotify.com/playlist/…` | Existing `SpotifyFetcher` (no auth, public playlists only) |
| `beatport.com/playlist/…` | Existing `BeatportScraper` |
| `1001tracklists.com/tracklist/…` | Direct scrape |

## Command

```bash
cratesync dig <URL>                    # dry-run: writes CSV only
cratesync dig <URL> --download         # also Soulseek-download every candidate
cratesync dig <URL> --key-filter       # also filter by Camelot-compatible key
cratesync dig <URL> --threshold 1      # loosen: keep noisier candidates
cratesync dig <URL> --bpm-window 5     # widen BPM tolerance from ±3 to ±5
cratesync dig <URL> --sets-per-seed 12 # scan more co-occurring sets per seed (slower)
```

Other knobs (rarely needed): `--weight-a`, `--weight-b` to retune the A/B mix (defaults wA=2, wB=1).

Outputs:
- CSV at `output/crates/<set-slug>.csv` with columns: `kind, artist, title, score, bpm, key, surfacing_charts, seed_tracks`.
  - `kind=SEED` rows are the actual songs from the source set (e.g. detected by YouTube Content ID for a YT URL). They appear first.
  - `kind=CANDIDATE` rows are the expanded similarity matches.
- Top 15 candidates printed to stdout as a preview.

## How it works (skim level)

1. **Extract seeds** via `TracklistExtractor` (waterfall above).
2. **Look up each seed on Beatport** for BPM/key/genre. If ≥50% of seeds match Beatport, the median BPM ± 3 becomes the BPM filter window. Otherwise BPM filtering is skipped and a warning is printed.
3. **Pool A — 1001tracklists co-occurrence**: for each seed, find its 1001tl track page, list sets that played it (default 8 per seed), scrape each set's tracklist, count co-occurring tracks (excluding seeds).
4. **Pool B — Beatport similar**: for each seed found on Beatport, scrape its track page's "Similar / Recommended" sections.
5. **Filter** by BPM window. Candidates without a known BPM pass through. Optional `--key-filter` adds Camelot compatibility on top (off by default — see "Decisions captured" below).
6. **Score** each candidate: `score = score_a × 2 + score_b × 1` (wA, wB configurable). Drop anything `< 2` — appearing in exactly one co-played set with no Beatport corroboration is noise.
7. **Sort** by total score descending, break ties by `score_a`.
8. **Write CSV** with seeds first (`kind=SEED`), then ranked candidates (`kind=CANDIDATE`).
9. If `--download`, pass **seeds + candidates** (in that order) to the existing `SoulseekClient.download_batch()`. Seeds are always included — they are the source-of-truth playlist, not optional.

## Pacing & politeness

1001tracklists' `robots.txt` sets `Crawl-delay: 8` for the default user-agent. The client honours that strictly: **8 seconds between requests**, with exponential backoff on 429/503, hard cap of 200 requests per run, and disallowed paths (`/js/`, `/user/`, `/action/`, `/projects/`) refused at the client layer. **A dig run can easily take 10–30 minutes** — most of that is waiting between requests. This is the price of staying polite.

Cache mitigates repeat cost:
- `output/cache/1001tl/` — 30-day TTL (tracklists are immutable once published).
- `output/cache/beatport/` — 7-day TTL.

Re-running the same dig is mostly cache hits and is fast.

## When things go wrong

- **"Could not auto-extract a tracklist"** + waiting for stdin → the waterfall exhausted (1001tl didn't have the set, YT description had no tracklist). Paste the tracklist manually (one `Artist - Title` per line, blank line to finish).
- **"No candidates met the score threshold"** → either seeds are too obscure for 1001tl, or all seeds are unique appearances. Try `--threshold 1` to keep single-set co-occurrences.
- **"BPM filter skipped — only X/Y seeds matched Beatport"** → seeds aren't well-indexed on Beatport. Pipeline still works; just no BPM filter. Output may include off-tempo tracks; prune in the CSV.
- **`OneKBudgetExceeded`** → hit 200 requests/run hard cap. Re-run; the cache will skip already-visited URLs. Or lower `--sets-per-seed`.
- **Many `[beatport] 403` lines** → Cloudflare is blocking us. Pipeline degrades gracefully; A still works. We don't bypass Cloudflare on principle.

## Reviewing the CSV

The CSV is meant to be opened and triaged. Key columns:

- `source = both` → strongest vibe match (corroborated by A and B). Always-include candidates.
- `source = A` with high `score_a` → played alongside multiple seeds across multiple sets. Real DJ-tested fits.
- `source = B` only → Beatport's catalog similarity. Useful but not vibe-verified — skim and prune.
- `seed_track` shows up to 3 of the seeds that surfaced this candidate. Lets you see *why* it's here.

When you're happy with the trimmed CSV, re-run `cratesync dig <URL> --download` to pull (the cache means seed extraction and similarity won't be redone if within TTL).

## Decisions captured (for future-me, so I don't second-guess)

These were debated and chosen during the design discussion:

- **No LLM ranker.** Pure A+B + BPM filter. User explicitly rejected LLM re-ranking.
- **No top-N cap.** Score threshold (≥2) gates the output instead. Vibe > quantity — the user wants "songs that capture the essence" even if that's only 15 tracks.
- **Weights wA=2, wB=1.** 1001tl co-occurrence is the stronger "this fits the same set" signal; Beatport similarity is catalog-level.
- **Key filter off by default.** BPM is essential, key is nice-to-have. The user can opt in with `--key-filter`.
- **Dry-run by default.** Soulseek queue slots are precious; the user reviews the CSV before committing.
- **Seeds always download with the crate.** The user explicitly wants the source set's actual tracklist on disk, not just the similarity expansion. The CSV marks them `kind=SEED` so they're easy to spot during review.

## Related code

- `cratesync/cli.py` — the `dig` command.
- `cratesync/tracklist_extractor.py` — seed extraction waterfall.
- `cratesync/onek_tracklists.py` — polite 1001tracklists scraper (shared with extractor).
- `cratesync/crate_dig.py` — `CrateDigger`, `BeatportLookup`, scoring, CSV writer.
- `cratesync/soulseek_client.py` — reused untouched for the `--download` step.
