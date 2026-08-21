---
name: download-music
description: Download tracks from a Spotify or Beatport playlist URL (or a single Spotify track URL) to the local library via Soulseek. Use when the user gives you a Spotify/Beatport playlist or track URL and wants the audio files on disk. For exploratory "find me tracks similar to this set" requests, use crate-dig instead.
---

# download-music

Downloads tracks from public Spotify or Beatport playlists to a local DJ library via Soulseek, using the `cratesync` CLI in this repo. The CLI wraps `sldl` (slsk-batchdl) and handles batch search, quality filtering, duplicate detection, and ID3 tagging.

## When to invoke

Use this skill when the user provides:
- A Spotify playlist URL (`open.spotify.com/playlist/...`)
- A Spotify track URL (`open.spotify.com/track/...`)
- A Beatport playlist URL (`beatport.com/playlist/...` or `beatport.com/playlists/share/...`)

…and wants those exact tracks pulled to disk.

Do **not** use this skill for "find me tracks similar to X" — that's `crate-dig`. Do not use it for YouTube URLs directly; YouTube goes through `crate-dig` (which extracts the tracklist first).

## Prerequisites (verify before running)

1. **`sldl` binary** exists and is executable. Default path: `tools/sldl` (configured in `config.yaml` under `soulseek.slsk_batchdl_path`). Check with `ls -l tools/sldl`. If missing, see `tools/README.md` for install.
2. **Soulseek credentials** in `config.yaml` under `soulseek.username` and `soulseek.password`. Both must be non-empty.
3. **The Soulseek account is sharing files.** This is a P2P etiquette requirement — peers ban accounts that leech. Cannot be verified from CLI; assume the user has it configured.
4. **Python deps installed**: `pip install -e .` from repo root, plus `pip install spotapi` for Spotify and `pip install slsk-batchdl` if using the pip-installed `sldl` instead of the bundled binary.

## Commands

### Spotify playlist or single track

```bash
cratesync download spotify <URL>
```

Flags:
- `--dry-run` — list tracks that would be downloaded, exit before searching Soulseek. Use this first if the user hasn't confirmed they want to commit to a long download.
- `-o <dir>` / `--output-dir <dir>` — override `download.directory` from config for this run.
- `-c <path>` / `--config <path>` — use a non-default config file.

Single Spotify *track* URLs go through the same command; the CLI sniffs `/playlist/` vs `/track/` in the URL. Note: as of this writing, single-track fetch in `spotify_fetcher.py` raises `NotImplementedError` — only playlists actually work. If the user has a single track, suggest they add it to a one-track playlist or that we add it manually.

### Beatport playlist

```bash
cratesync download beatport <URL>
```

Same flags as Spotify. Beatport scraping is brittle (no official API). If it errors, suggest the user export the playlist via [Soundiiz](https://soundiiz.com/) to CSV and we'll handle it from there.

### Inspect history

```bash
cratesync history              # last 10 entries
cratesync history --limit 50   # last 50
```

Shows successful/failed/skipped counts and recent attempts. Useful when the user asks "did I already download this?" or "what failed last run?"

### Configuration

```bash
cratesync config show
cratesync config set-download-dir <path>
```

Most other settings (quality preference, length tolerance, timeouts) are edited directly in `config.yaml`.

## What happens on a download run

1. Fetch playlist metadata from Spotify (SpotAPI, no auth needed — public playlists only) or scrape Beatport.
2. Diff against `history.json` (managed by `cratesync.history`). Already-downloaded tracks are skipped, not re-fetched.
3. Build a temporary CSV (`Artist, Title, Album, Length`) and invoke `sldl` once for the whole batch (not one-per-track — batching is much faster and reuses the Soulseek connection).
4. `sldl` searches and downloads with quality filter (320kbps MP3 preferred, falls back to WAV/FLAC) and a length tolerance window from `config.yaml` (default 15s — prevents grabbing radio edits when the user wanted an extended mix).
5. Files land in temp dirs like `downloads/tmp.../`; the client consolidates them into the root `downloads/` dir and removes the temp dirs.
6. Each result is matched back to its requested track by filename fuzzy match (title and artist substrings), then ID3-tagged via `mutagen`.
7. History is updated. Summary printed: successful / failed counts.

## When things go wrong

- **`slsk-batchdl binary not found`** → `tools/sldl` is missing or not executable. `chmod +x tools/sldl` or re-download per `tools/README.md`.
- **`Soulseek credentials not configured`** → `config.yaml` has empty `soulseek.username` or `soulseek.password`. Ask the user to fill them.
- **`Could not fetch playlist`** → most often the Spotify playlist is private. SpotAPI only works with public playlists. Ask the user to make it public or share a link to a public mirror.
- **Beatport scraper fails** → expected; their HTML changes. Fall back to Soundiiz CSV export.
- **`Track not found on Soulseek or download failed`** for many tracks → check that the user's Soulseek account is sharing files. Peers refuse uploads to non-sharing leechers, which manifests as "no results found" even when the track exists on the network.
- **Wrong version downloaded** (radio edit instead of extended) → tighten `soulseek.length_tolerance` in `config.yaml`, or supply `--length-tol` overrides. The default is 15s.

## Where files end up

- Audio files: `downloads/` (from `download.directory` in config).
- Filenames: `Title - Artist.mp3` (Rekordbox-friendly; format string in `naming.format`).
- History DB: `history.json` in repo root.
- Logs: stdout only — no file logging.

## Related skills and code

- For "find me tracks like this set" → use `crate-dig` instead.
- Core implementation: `cratesync/cli.py` (Click commands), `cratesync/soulseek_client.py` (sldl wrapper, batch logic), `cratesync/spotify_fetcher.py`, `cratesync/beatport_scraper.py`, `cratesync/history.py`, `cratesync/file_manager.py` (ID3 tagging, validation).
- Config: `config.yaml` at repo root.
