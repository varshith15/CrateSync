"""Command-line interface for CrateSync."""

import sys
import click
from pathlib import Path
from colorama import init, Fore, Style
from tqdm import tqdm

from cratesync.config import get_config
from cratesync.models import Track
from cratesync.spotify_fetcher import SpotifyFetcher
from cratesync.beatport_scraper import BeatportScraper
from cratesync.file_manager import FileManager
from cratesync.history import DownloadHistory
from cratesync.soulseek_client import SoulseekClient
from cratesync.tracklist_extractor import TracklistExtractor
from cratesync.crate_dig import CrateDigger, write_crate_csv

# Initialize colorama for cross-platform colored output
init(autoreset=True)


@click.group()
@click.version_option(version="0.1.0")
def main():
    """
    CrateSync - Automated DJ Library Downloader
    
    Downloads high-quality tracks (320kbps MP3 or WAV) from Spotify/Beatport
    playlists via Soulseek, with proper formatting for Rekordbox.
    
    No Spotify API credentials required!
    """
    pass


@main.group()
def download():
    """Download tracks from playlists or individual URLs."""
    pass


@download.command(name="spotify")
@click.argument("url")
@click.option("--config", "-c", help="Path to config file")
@click.option("--output-dir", "-o", help="Output directory (overrides config)")
@click.option("--dry-run", is_flag=True, help="Show what would be downloaded without downloading")
def download_spotify(url: str, config: str, output_dir: str, dry_run: bool):
    """
    Download tracks from Spotify playlist or track URL.
    
    Examples:
        cratesync download spotify https://open.spotify.com/playlist/...
        cratesync download spotify https://open.spotify.com/track/... -o /path/to/output
        cratesync download spotify https://open.spotify.com/playlist/... --dry-run
    """
    try:
        # Load configuration
        cfg = get_config(config)
        
        # Override download directory if specified
        if output_dir:
            cfg.set("download.directory", output_dir)
        
        print(f"{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}CrateSync - Spotify Downloader")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        
        # Initialize components
        print(f"{Fore.YELLOW}Initializing...{Style.RESET_ALL}")
        spotify = SpotifyFetcher()
        file_manager = FileManager(cfg.download_directory)
        history = DownloadHistory()
        
        # Determine if it's a playlist or single track
        if "playlist" in url:
            # Fetch playlist
            print(f"\n{Fore.CYAN}Fetching Spotify playlist...{Style.RESET_ALL}")
            playlist = spotify.fetch_playlist(url)
            tracks = playlist.tracks
            
            print(f"\n{Fore.GREEN}✓ Found {len(tracks)} tracks in '{playlist.name}'{Style.RESET_ALL}")
        
        elif "track" in url:
            # Fetch single track
            print(f"\n{Fore.CYAN}Fetching Spotify track...{Style.RESET_ALL}")
            track = spotify.fetch_track(url)
            tracks = [track]
            
            print(f"\n{Fore.GREEN}✓ Found track: {track}{Style.RESET_ALL}")
        
        else:
            print(f"{Fore.RED}✗ Invalid Spotify URL. Must be a playlist or track URL.{Style.RESET_ALL}")
            sys.exit(1)
        
        # Check for duplicates
        print(f"\n{Fore.CYAN}Checking for already downloaded tracks...{Style.RESET_ALL}")
        tracks_to_download = []
        skipped_tracks = []
        
        for track in tracks:
            is_downloaded, entry = history.is_downloaded(track)
            if is_downloaded:
                skipped_tracks.append(track)
                downloaded_at = entry.get("downloaded_at", "unknown date") if entry else "unknown date"
                print(f"{Fore.YELLOW}[SKIP] {track} - Already downloaded on {downloaded_at[:10]}{Style.RESET_ALL}")
            else:
                tracks_to_download.append(track)
        
        if not tracks_to_download:
            print(f"\n{Fore.GREEN}All tracks already downloaded! Nothing to do.{Style.RESET_ALL}")
            return
        
        print(f"\n{Fore.CYAN}Tracks to download: {len(tracks_to_download)}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Skipped (already downloaded): {len(skipped_tracks)}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}Download directory: {cfg.download_directory}{Style.RESET_ALL}")
        
        # Display tracks that would be downloaded
        print(f"\n{Fore.CYAN}Tracks ready for download:{Style.RESET_ALL}\n")
        for i, track in enumerate(tracks_to_download, 1):
            print(f"{i}. {Fore.GREEN}{track.artist}{Style.RESET_ALL} - {Fore.CYAN}{track.title}{Style.RESET_ALL}")
            if track.album:
                print(f"   Album: {track.album}")
            if track.duration_ms:
                duration_min = track.duration_ms // 60000
                duration_sec = (track.duration_ms % 60000) // 1000
                print(f"   Duration: {duration_min}:{duration_sec:02d}")
            print(f"   Search query: {track.to_search_query()}")
            print(f"   Output filename: {track.to_filename()}")
            print()
        
        # Dry run - just show what would be downloaded
        if dry_run:
            print(f"\n{Fore.YELLOW}Dry run complete - no files downloaded{Style.RESET_ALL}")
            return
        
        # Actually download tracks
        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}Starting downloads via Soulseek...")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        
        try:
            slsk_client = SoulseekClient(cfg, file_manager)
            results = slsk_client.download_batch(tracks_to_download)
            
            # Update history
            for result in results:
                if result.success:
                    history.add_download(
                        track=result.track,
                        success=True,
                        file_path=result.file_path,
                        quality=result.quality or "unknown"
                    )
                    print(f"{Fore.GREEN}✓ {result.track}{Style.RESET_ALL}")
                else:
                    history.add_download(
                        track=result.track,
                        success=False,
                        error_message=result.error_message
                    )
                    print(f"{Fore.RED}✗ {result.track} - {result.error_message}{Style.RESET_ALL}")
            
            # Summary
            successful = sum(1 for r in results if r.success)
            failed = len(results) - successful
            
            print(f"\n{Fore.CYAN}{'='*60}")
            print(f"{Fore.CYAN}Download Summary")
            print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
            print(f"{Fore.GREEN}Successful: {successful}{Style.RESET_ALL}")
            print(f"{Fore.RED}Failed: {failed}{Style.RESET_ALL}")
            print(f"\nFiles saved to: {cfg.download_directory}")
        
        except RuntimeError as e:
            print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
            print(f"\n{Fore.YELLOW}Make sure you have:{Style.RESET_ALL}")
            print(f"1. slsk-batchdl (sldl) installed - see tools/sldl or download from GitHub")
            print(f"2. Soulseek credentials configured in config.yaml")
            print(f"3. Files shared in your Soulseek client (REQUIRED for P2P)")
            sys.exit(1)
    
    except Exception as e:
        print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


@download.command(name="beatport")
@click.argument("url")
@click.option("--config", "-c", help="Path to config file")
@click.option("--output-dir", "-o", help="Output directory (overrides config)")
@click.option("--dry-run", is_flag=True, help="Show what would be downloaded without downloading")
def download_beatport(url: str, config: str, output_dir: str, dry_run: bool):
    """
    Download tracks from Beatport playlist URL.
    
    Examples:
        cratesync download beatport https://www.beatport.com/playlist/...
        cratesync download beatport https://www.beatport.com/playlists/share/... -o /path/to/output
        cratesync download beatport https://www.beatport.com/playlist/... --dry-run
    """
    try:
        # Load configuration
        cfg = get_config(config)
        
        # Override download directory if specified
        if output_dir:
            cfg.set("download.directory", output_dir)
        
        print(f"{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}CrateSync - Beatport Downloader")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        
        # Initialize components
        print(f"{Fore.YELLOW}Initializing...{Style.RESET_ALL}")
        beatport = BeatportScraper()
        file_manager = FileManager(cfg.download_directory)
        history = DownloadHistory()
        
        # Fetch playlist
        print(f"\n{Fore.CYAN}Fetching Beatport playlist...{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Note: Beatport scraping may be unreliable. Consider using Soundiiz if this fails.{Style.RESET_ALL}")
        
        playlist = beatport.fetch_playlist(url)
        tracks = playlist.tracks
        
        print(f"\n{Fore.GREEN}✓ Found {len(tracks)} tracks in '{playlist.name}'{Style.RESET_ALL}")
        
        # Check for duplicates
        print(f"\n{Fore.CYAN}Checking for already downloaded tracks...{Style.RESET_ALL}")
        tracks_to_download = []
        
        for track in tracks:
            is_downloaded, entry = history.is_downloaded(track)
            if is_downloaded:
                downloaded_at = entry.get("downloaded_at", "unknown date") if entry else "unknown date"
                print(f"{Fore.YELLOW}[SKIP] {track} - Already downloaded on {downloaded_at[:10]}{Style.RESET_ALL}")
            else:
                tracks_to_download.append(track)
        
        if not tracks_to_download:
            print(f"\n{Fore.GREEN}All tracks already downloaded! Nothing to do.{Style.RESET_ALL}")
            return
        
        print(f"\n{Fore.CYAN}Tracks to download: {len(tracks_to_download)}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}Download directory: {cfg.download_directory}{Style.RESET_ALL}")
        
        # Display tracks
        print(f"\n{Fore.CYAN}Tracks ready for download:{Style.RESET_ALL}\n")
        for i, track in enumerate(tracks_to_download, 1):
            print(f"{i}. {Fore.GREEN}{track.artist}{Style.RESET_ALL} - {Fore.CYAN}{track.title}{Style.RESET_ALL}")
            if track.bpm:
                print(f"   BPM: {track.bpm}")
            if track.key:
                print(f"   Key: {track.key}")
            print(f"   Output filename: {track.to_filename()}")
            print()
        
        # Dry run - just show what would be downloaded
        if dry_run:
            print(f"\n{Fore.YELLOW}Dry run complete - no files downloaded{Style.RESET_ALL}")
            return
        
        # Actually download tracks
        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}Starting downloads via Soulseek...")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        
        try:
            slsk_client = SoulseekClient(cfg, file_manager)
            results = slsk_client.download_batch(tracks_to_download)
            
            # Update history
            for result in results:
                if result.success:
                    history.add_download(
                        track=result.track,
                        success=True,
                        file_path=result.file_path,
                        quality=result.quality or "unknown"
                    )
                    print(f"{Fore.GREEN}✓ {result.track}{Style.RESET_ALL}")
                else:
                    history.add_download(
                        track=result.track,
                        success=False,
                        error_message=result.error_message
                    )
                    print(f"{Fore.RED}✗ {result.track} - {result.error_message}{Style.RESET_ALL}")
            
            # Summary
            successful = sum(1 for r in results if r.success)
            failed = len(results) - successful
            
            print(f"\n{Fore.CYAN}{'='*60}")
            print(f"{Fore.CYAN}Download Summary")
            print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
            print(f"{Fore.GREEN}Successful: {successful}{Style.RESET_ALL}")
            print(f"{Fore.RED}Failed: {failed}{Style.RESET_ALL}")
            print(f"\nFiles saved to: {cfg.download_directory}")
        
        except RuntimeError as e:
            print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
            print(f"\n{Fore.YELLOW}Make sure you have:{Style.RESET_ALL}")
            print(f"1. slsk-batchdl (sldl) installed - see tools/sldl or download from GitHub")
            print(f"2. Soulseek credentials configured in config.yaml")
            print(f"3. Files shared in your Soulseek client (REQUIRED for P2P)")
            sys.exit(1)
    
    except Exception as e:
        print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


@main.command()
@click.argument("url")
@click.option("--config", "-c", help="Path to config file")
@click.option("--output-dir", "-o", help="Crate CSV output directory (default: output/crates)")
@click.option("--download", is_flag=True, help="After writing the CSV, download all candidates via Soulseek.")
@click.option("--bpm-window", default=3, show_default=True, help="BPM tolerance ± median seed BPM.")
@click.option("--threshold", default=2, show_default=True, help="Minimum co-occurrence count to keep a candidate.")
@click.option("--charts-per-seed", default=5, show_default=True, help="Number of Beatport DJ charts to scan per seed.")
def dig(
    url: str,
    config: str,
    output_dir: str,
    download: bool,
    bpm_window: int,
    threshold: int,
    charts_per_seed: int,
):
    """
    Crate-dig: given a YouTube / Spotify / Beatport / 1001tracklists set URL,
    extract its tracklist, expand to similar tracks (1001tl co-occurrence +
    Beatport similar), filter by BPM, and write a ranked CSV.

    By default, writes the CSV only (review first). Pass --download to also
    pull every candidate via Soulseek.

    Examples:
        cratesync dig https://www.youtube.com/watch?v=...
        cratesync dig https://open.spotify.com/playlist/... --download
        cratesync dig https://www.1001tracklists.com/tracklist/.../...html
    """
    try:
        cfg = get_config(config)

        print(f"{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}CrateSync - Crate Dig")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")

        extractor = TracklistExtractor(verbose=True)
        extracted = extractor.extract(url)

        print(f"\n{Fore.GREEN}✓ Seed tracklist: {len(extracted.tracks)} tracks "
              f"({extracted.source}){Style.RESET_ALL}")
        for i, t in enumerate(extracted.tracks[:10], 1):
            print(f"  {i}. {t.artist} - {t.title}")
        if len(extracted.tracks) > 10:
            print(f"  ... and {len(extracted.tracks) - 10} more")

        digger = CrateDigger(
            score_threshold=threshold,
            bpm_window=bpm_window,
            charts_per_seed=charts_per_seed,
            verbose=True,
        )

        print(f"\n{Fore.CYAN}Expanding candidates via Beatport DJ charts...{Style.RESET_ALL}")
        result = digger.dig(extracted)

        if not result.candidates:
            print(f"\n{Fore.YELLOW}No candidates met the score threshold ({threshold}). "
                  f"Try --threshold 1 or check that 1001tl found your seeds.{Style.RESET_ALL}")
            return

        out_dir_path = Path(output_dir) if output_dir else Path("output/crates")
        csv_path = write_crate_csv(result, out_dir_path)

        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}Crate ready: {len(result.candidates)} tracks")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        print(f"CSV: {csv_path}")
        if result.bpm_window:
            print(f"BPM window: {result.bpm_window[0]}–{result.bpm_window[1]}")
        else:
            print(f"BPM filter: skipped (insufficient Beatport seed matches)")

        print(f"\n{Fore.CYAN}Top 15:{Style.RESET_ALL}")
        for i, c in enumerate(result.candidates[:15], 1):
            tag = f"[score={c.score}]"
            bpm_str = f" {c.bpm}bpm" if c.bpm else ""
            print(f"  {i:2d}. {tag:12s} {c.track.artist} - {c.track.title}{bpm_str}")

        if not download:
            print(f"\n{Fore.YELLOW}Dry run (default). Review the CSV, then re-run with "
                  f"--download to pull via Soulseek.{Style.RESET_ALL}")
            return

        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}Downloading {len(result.candidates)} tracks via Soulseek...")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")

        file_manager = FileManager(cfg.download_directory)
        history_db = DownloadHistory()
        slsk = SoulseekClient(cfg, file_manager)

        # Seeds (the actual songs from the source set) come first, then similarity
        # candidates. Seeds are the authoritative tracklist — always download them
        # alongside the expanded crate.
        tracks_to_download = list(result.seeds) + [c.track for c in result.candidates]

        # Skip already-downloaded tracks
        pending: list[Track] = []
        for t in tracks_to_download:
            already, entry = history_db.is_downloaded(t)
            if already:
                print(f"{Fore.YELLOW}[SKIP] {t}{Style.RESET_ALL}")
                continue
            pending.append(t)

        if not pending:
            print(f"\n{Fore.GREEN}All candidates already downloaded.{Style.RESET_ALL}")
            return

        results = slsk.download_batch(pending)
        for r in results:
            history_db.add_download(r)
            if r.success:
                print(f"{Fore.GREEN}✓ {r.track}{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}✗ {r.track} - {r.error_message}{Style.RESET_ALL}")

        ok = sum(1 for r in results if r.success)
        print(f"\n{Fore.GREEN}Successful: {ok} / {len(results)}{Style.RESET_ALL}")
        print(f"Files in: {cfg.download_directory}")

    except Exception as e:
        print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


@main.command()
@click.option("--config", "-c", help="Path to config file")
@click.option("--limit", "-l", default=10, help="Number of recent entries to show")
def history(config: str, limit: int):
    """View download history and statistics."""
    try:
        cfg = get_config(config)
        hist = DownloadHistory()
        
        print(f"{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}Download History")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        
        # Show statistics
        stats = hist.get_stats()
        
        print(f"{Fore.CYAN}Statistics:{Style.RESET_ALL}")
        print(f"  Total downloads: {stats['total']}")
        print(f"  {Fore.GREEN}Successful: {stats['successful']}{Style.RESET_ALL}")
        print(f"  {Fore.YELLOW}Skipped: {stats['skipped']}{Style.RESET_ALL}")
        print(f"  {Fore.RED}Failed: {stats['failed']}{Style.RESET_ALL}")
        
        if stats['quality_breakdown']:
            print(f"\n{Fore.CYAN}Quality breakdown:{Style.RESET_ALL}")
            for quality, count in stats['quality_breakdown'].items():
                print(f"  {quality}: {count}")
        
        # Show recent downloads
        recent = hist.get_recent(limit)
        
        if recent:
            print(f"\n{Fore.CYAN}Recent downloads (last {limit}):{Style.RESET_ALL}\n")
            for entry in recent:
                status = f"{Fore.GREEN}✓{Style.RESET_ALL}" if entry.get("success") else f"{Fore.RED}✗{Style.RESET_ALL}"
                title = entry.get("title", "Unknown")
                artist = entry.get("artist", "Unknown")
                quality = entry.get("quality", "unknown")
                date = entry.get("downloaded_at", "")[:10]
                
                print(f"{status} {artist} - {title}")
                print(f"   Quality: {quality} | Date: {date}")
                print()
        else:
            print(f"\n{Fore.YELLOW}No download history yet.{Style.RESET_ALL}")
    
    except Exception as e:
        print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
        sys.exit(1)


@main.group()
def config_cmd():
    """Manage configuration."""
    pass


@config_cmd.command(name="show")
@click.option("--config", "-c", help="Path to config file")
def config_show(config: str):
    """Show current configuration."""
    try:
        cfg = get_config(config)
        
        print(f"{Fore.CYAN}{'='*60}")
        print(f"{Fore.CYAN}Current Configuration")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
        
        print(f"{Fore.CYAN}Config file:{Style.RESET_ALL} {cfg.config_path}")
        print(f"{Fore.CYAN}Download directory:{Style.RESET_ALL} {cfg.download_directory}")
        print(f"{Fore.CYAN}Preferred quality:{Style.RESET_ALL} {', '.join(cfg.preferred_quality)}")
        print(f"{Fore.CYAN}Soulseek timeout:{Style.RESET_ALL} {cfg.soulseek_timeout}s")
        print(f"{Fore.CYAN}Max retries:{Style.RESET_ALL} {cfg.max_retries}")
        print(f"{Fore.CYAN}Search delay:{Style.RESET_ALL} {cfg.search_delay}s")
        print(f"{Fore.CYAN}Naming format:{Style.RESET_ALL} {cfg.naming_format}")
    
    except Exception as e:
        print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
        sys.exit(1)


@config_cmd.command(name="set-download-dir")
@click.argument("directory")
@click.option("--config", "-c", help="Path to config file")
def config_set_dir(directory: str, config: str):
    """Set download directory."""
    try:
        cfg = get_config(config)
        cfg.set("download.directory", directory)
        cfg.save()
        
        print(f"{Fore.GREEN}✓ Download directory set to: {directory}{Style.RESET_ALL}")
    
    except Exception as e:
        print(f"\n{Fore.RED}✗ Error: {e}{Style.RESET_ALL}")
        sys.exit(1)


if __name__ == "__main__":
    main()

