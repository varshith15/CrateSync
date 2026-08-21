"""Soulseek client wrapper using slsk-batchdl."""

import subprocess
import time
import csv
import tempfile
import os
from pathlib import Path
from typing import Optional, List, Tuple
import shutil

from cratesync.models import Track, DownloadResult
from cratesync.file_manager import FileManager
from cratesync.config import Config


class SoulseekClient:
    """Wrapper around slsk-batchdl for downloading tracks from Soulseek."""
    
    def __init__(self, config: Config, file_manager: FileManager):
        """
        Initialize Soulseek client.
        
        Args:
            config: Configuration object
            file_manager: File manager for validation and tagging
        """
        self.config = config
        self.file_manager = file_manager
        
        # Check if slsk-batchdl is configured and executable
        if not self._check_slsk_installed():
            # If not found at configured path, check if it's just "sldl" or "slsk-batchdl" in PATH
            if shutil.which("sldl") or shutil.which("slsk-batchdl"):
                print("Warning: configured slsk_batchdl_path not found, but 'sldl' or 'slsk-batchdl' is in PATH.")
            else:
                raise RuntimeError(
                    f"slsk-batchdl binary not found at {self.config.slsk_batchdl_path}. "
                    "Please update config.yaml with the correct path."
                )
    
    def _check_slsk_installed(self) -> bool:
        """Check if slsk-batchdl binary exists and is executable."""
        path = Path(self.config.slsk_batchdl_path).expanduser().resolve()
        return path.exists() and os.access(path, os.X_OK)
    
    def download_track(self, track: Track, retry_count: int = 0) -> DownloadResult:
        """
        Download a single track from Soulseek.
        
        Args:
            track: Track to download
            retry_count: Current retry attempt
        
        Returns:
            DownloadResult with success status and file path
        """
        print(f"\n{'='*60}")
        print(f"Downloading: {track}")
        print(f"{'='*60}")
        
        # Check if username/password are configured
        if not self.config.soulseek_username or not self.config.soulseek_password:
            return DownloadResult(
                track=track,
                success=False,
                error_message="Soulseek credentials not configured. Please update config.yaml."
            )

        # Try each quality preference
        for quality in self.config.preferred_quality:
            print(f"\nAttempting download with quality: {quality}")
            
            result = self._attempt_download(track, quality)
            
            if result.success:
                print(f"✓ Successfully downloaded: {track}")
                return result
            
            print(f"✗ Failed to download with quality {quality}: {result.error_message}")
            
            # Add delay between quality attempts
            time.sleep(2)
        
        # All quality attempts failed
        if retry_count < self.config.max_retries:
            print(f"\nRetrying download ({retry_count + 1}/{self.config.max_retries})...")
            time.sleep(5)
            return self.download_track(track, retry_count + 1)
        
        return DownloadResult(
            track=track,
            success=False,
            error_message=f"Failed to download after {self.config.max_retries} retries"
        )
    
    def _attempt_download(self, track: Track, quality: str) -> DownloadResult:
        """
        Attempt to download track with specific quality.
        
        Args:
            track: Track to download
            quality: Quality preference ("320", "wav", etc.)
        
        Returns:
            DownloadResult
        """
        try:
            # Create temporary CSV file for slsk-batchdl
            # We use a header row and explicit columns to be safe
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
                csv_path = f.name
                writer = csv.writer(f)
                
                # Header
                writer.writerow(["Artist", "Title", "Album", "Length"])
                
                # Data
                writer.writerow([
                    track.artist,
                    track.title,
                    track.album or "",
                    str(track.duration_ms // 1000) if track.duration_ms else ""
                ])
            
            try:
                # Run slsk-batchdl
                result = self._run_slsk_batchdl(
                    csv_path,
                    track, # Pass track object for metadata
                    quality
                )
                
                if result:
                    return result
                
                return DownloadResult(
                    track=track,
                    success=False,
                    error_message=f"No suitable files found for quality: {quality}"
                )
            
            finally:
                # Clean up temporary CSV
                Path(csv_path).unlink(missing_ok=True)
        
        except Exception as e:
            return DownloadResult(
                track=track,
                success=False,
                error_message=f"Download error: {e}"
            )
    
    def _run_slsk_batchdl(
        self,
        csv_path: str,
        track: Track,
        quality: str
    ) -> Optional[DownloadResult]:
        """
        Run slsk-batchdl command.
        
        Args:
            csv_path: Path to CSV file
            track: Track object
            quality: Quality preference
        
        Returns:
            DownloadResult if successful, None otherwise
        """
        try:
            binary_path = str(Path(self.config.slsk_batchdl_path).expanduser().resolve())
            
            # Build slsk-batchdl command
            cmd = [
                binary_path,
                "--input-type", "csv",
                "--input", csv_path,
                "--path", str(self.config.download_directory),
                "--user", self.config.soulseek_username,
                "--pass", self.config.soulseek_password,
                "--artist-col", "Artist",
                "--title-col", "Title",
                "--album-col", "Album",
                "--length-col", "Length",
                "--connect-timeout", "20000", # 20s login timeout
                "--search-timeout", str(self.config.soulseek_timeout * 1000), # ms
                "--max-stale-time", "60000", # 60s max download stall time
                "--fast-search", # Start downloading as soon as a good file is found
                "--no-skip-existing", # We handle history check in main loop
            ]
            
            # Add length tolerance if we have duration information
            if track.duration_ms and self.config.length_tolerance > 0:
                # Hard requirement: reject files that differ by more than configured tolerance
                # This prevents downloading wrong versions (radio edits, extended mixes, live versions)
                cmd.extend(["--length-tol", str(self.config.length_tolerance)])
                # Preference: prefer files within half the tolerance of target length
                pref_tol = max(3, self.config.length_tolerance // 3)
                cmd.extend(["--pref-length-tol", str(pref_tol)])
            
            # Add quality-specific flags
            if quality == "320":
                # Use preferred bitrate instead of hard minimum requirement
                # This will prefer 320kbps+ MP3s but accept lower bitrates if needed
                cmd.extend(["--format", "mp3"])
                cmd.extend(["--pref-min-bitrate", "320"])
            elif quality == "wav":
                # Accept any lossless format, prefer FLAC
                cmd.extend(["--format", "wav,aiff,flac"])
                cmd.extend(["--pref-format", "flac"])
            
            print(f"Running: {' '.join(cmd).replace(self.config.soulseek_password, '********')}")
            
            # Run command
            process = subprocess.run(
                cmd,
                capture_output=True,
                text=True
            )
            
            if process.returncode != 0:
                print(f"slsk-batchdl failed with code {process.returncode}")
                print(f"Stderr: {process.stderr}")
                return None

            # Check stdout for success messages or parse logs
            # This part depends on sldl output format. 
            # For now, we'll check if any new file appeared in the download directory
            # matching the track title.
            
            # TODO: Improve file detection based on sldl output or by scanning directory
            # For now, simplistic check:
            
            print(f"Stdout: {process.stdout[:500]}...") # Print first 500 chars for debugging
            
            # Check if the download was successful by looking for "Succeeded:" in stdout
            if "Succeeded:" in process.stdout:
                # Search for the downloaded file recursively in subdirectories
                # sldl creates subdirectories for batches
                found_files = list(self.config.download_directory.rglob(f"*{track.title}*"))
                
                # Filter out index files
                found_files = [f for f in found_files if not f.name.startswith('_index')]
                
                if found_files:
                    # Pick the most recently modified file
                    newest_file = max(found_files, key=os.path.getmtime)
                    return DownloadResult(
                        track=track,
                        success=True,
                        file_path=str(newest_file)
                    )
                else:
                    # File was downloaded but we can't find it
                    # Try searching for any audio file in subdirectories
                    audio_extensions = ['.mp3', '.flac', '.wav', '.m4a', '.aiff']
                    for ext in audio_extensions:
                        found_files = list(self.config.download_directory.rglob(f"*{ext}"))
                        found_files = [f for f in found_files if not f.name.startswith('_index')]
                        if found_files:
                            # Pick the most recently modified file
                            newest_file = max(found_files, key=os.path.getmtime)
                            return DownloadResult(
                                track=track,
                                success=True,
                                file_path=str(newest_file)
                            )

            return None
        
        except Exception as e:
            print(f"Error running slsk-batchdl: {e}")
            return None
    
    def download_batch(self, tracks: List[Track]) -> List[DownloadResult]:
        """
        Download multiple tracks in a single batch operation.
        
        This is much more efficient than downloading one-by-one, as sldl can
        search and download multiple tracks in parallel.
        
        Args:
            tracks: List of tracks to download
        
        Returns:
            List of DownloadResults
        """
        print(f"\n{'='*60}")
        print(f"Batch downloading {len(tracks)} tracks")
        print(f"{'='*60}")
        
        # Check if username/password are configured
        if not self.config.soulseek_username or not self.config.soulseek_password:
            return [
                DownloadResult(
                    track=track,
                    success=False,
                    error_message="Soulseek credentials not configured. Please update config.yaml."
                )
                for track in tracks
            ]
        
        # Create CSV file with all tracks
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, newline='') as f:
            csv_path = f.name
            writer = csv.writer(f)
            
            # Header
            writer.writerow(["Artist", "Title", "Album", "Length"])
            
            # Data
            for track in tracks:
                writer.writerow([
                    track.artist,
                    track.title,
                    track.album or "",
                    str(track.duration_ms // 1000) if track.duration_ms else ""
                ])
        
        try:
            # Download all tracks in one batch
            return self._run_slsk_batchdl_batch(csv_path, tracks)
        
        finally:
            # Clean up temporary CSV
            Path(csv_path).unlink(missing_ok=True)
    
    def _run_slsk_batchdl_batch(self, csv_path: str, tracks: List[Track]) -> List[DownloadResult]:
        """
        Run slsk-batchdl for a batch of tracks.
        
        Args:
            csv_path: Path to CSV file with all tracks
            tracks: List of Track objects
        
        Returns:
            List of DownloadResults
        """
        try:
            binary_path = str(Path(self.config.slsk_batchdl_path).expanduser().resolve())
            
            # Build slsk-batchdl command
            cmd = [
                binary_path,
                "--input-type", "csv",
                "--input", csv_path,
                "--path", str(self.config.download_directory),
                "--user", self.config.soulseek_username,
                "--pass", self.config.soulseek_password,
                "--artist-col", "Artist",
                "--title-col", "Title",
                "--album-col", "Album",
                "--length-col", "Length",
                "--connect-timeout", "20000",
                "--search-timeout", str(self.config.search_timeout * 1000),
                "--max-stale-time", str(self.config.max_stale_time * 1000),
                "--fast-search",
                # sldl skips already-downloaded tracks by default; leaving that
                # on makes an interrupted batch resumable.
                "--concurrent-downloads", str(self.config.concurrent_downloads),
                "--searches-per-time", "5000",  # Allow 5 searches per 5 seconds
                "--searches-renew-time", "5000",
            ]
            
            # Add quality preferences
            quality = self.config.preferred_quality[0] if self.config.preferred_quality else "320"
            if quality == "320":
                cmd.extend(["--format", "mp3"])
                cmd.extend(["--pref-min-bitrate", "320"])
            elif quality == "wav":
                cmd.extend(["--format", "wav,aiff,flac"])
                cmd.extend(["--pref-format", "flac"])
            
            # Add length tolerance if configured
            if self.config.length_tolerance > 0:
                cmd.extend(["--length-tol", str(self.config.length_tolerance)])
                pref_tol = max(3, self.config.length_tolerance // 3)
                cmd.extend(["--pref-length-tol", str(pref_tol)])
            
            print(f"Starting batch download with sldl...")
            print(f"Output directory: {self.config.download_directory}")
            print(f"Quality preference: {quality}")
            print(f"Concurrent downloads: 2")
            print()
            
            # Run command
            process = subprocess.run(
                cmd,
                capture_output=True,
                text=True
            )
            
            print(f"\nBatch download completed with exit code: {process.returncode}")
            
            if process.returncode != 0:
                print(f"Stderr: {process.stderr}")
            
            # Move files out of temp directories that sldl creates
            self._consolidate_temp_directories()
            
            # Parse results - match downloaded files to tracks
            results = self._parse_batch_results(tracks)
            
            return results
        
        except Exception as e:
            print(f"Error running batch download: {e}")
            return [
                DownloadResult(
                    track=track,
                    success=False,
                    error_message=f"Batch download error: {e}"
                )
                for track in tracks
            ]
    
    def _consolidate_temp_directories(self):
        """
        Move files from temporary directories created by sldl to the main download directory.
        
        sldl creates directories like 'tmp12dj2af3' for batch downloads.
        We want to move all files to the main directory and clean up.
        """
        download_dir = self.config.download_directory
        
        # Find all temp directories (start with 'tmp')
        temp_dirs = [d for d in download_dir.iterdir() if d.is_dir() and d.name.startswith('tmp')]
        
        if not temp_dirs:
            return
        
        print(f"\nConsolidating files from {len(temp_dirs)} temporary directories...")
        
        audio_extensions = ['.mp3', '.flac', '.wav', '.m4a', '.aiff']
        moved_count = 0
        
        for temp_dir in temp_dirs:
            # Find all audio files in this temp directory
            for audio_file in temp_dir.rglob('*'):
                if audio_file.is_file() and audio_file.suffix.lower() in audio_extensions:
                    # Skip index files
                    if audio_file.name.startswith('_index'):
                        continue
                    
                    # Move file to main download directory
                    destination = download_dir / audio_file.name
                    
                    # Handle name conflicts
                    counter = 1
                    while destination.exists():
                        stem = audio_file.stem
                        ext = audio_file.suffix
                        destination = download_dir / f"{stem}_{counter}{ext}"
                        counter += 1
                    
                    try:
                        shutil.move(str(audio_file), str(destination))
                        moved_count += 1
                    except Exception as e:
                        print(f"Warning: Could not move {audio_file.name}: {e}")
            
            # Remove empty temp directory
            try:
                shutil.rmtree(temp_dir)
            except Exception as e:
                print(f"Warning: Could not remove temp directory {temp_dir.name}: {e}")
        
        if moved_count > 0:
            print(f"✓ Moved {moved_count} files to {download_dir}")
    
    def _parse_batch_results(self, tracks: List[Track]) -> List[DownloadResult]:
        """
        Parse batch download results by scanning the download directory.
        
        Args:
            tracks: List of tracks that were requested
        
        Returns:
            List of DownloadResults
        """
        results = []
        download_dir = self.config.download_directory
        
        # Get all audio files in download directory (only at root level, not subdirs)
        audio_extensions = ['.mp3', '.flac', '.wav', '.m4a', '.aiff']
        audio_files = []
        for ext in audio_extensions:
            audio_files.extend(download_dir.glob(f"*{ext}"))
        
        # Filter out index files
        audio_files = [
            f for f in audio_files 
            if not f.name.startswith('_index')
        ]
        
        # Only consider files modified in the last 5 minutes (recent downloads)
        current_time = time.time()
        recent_audio_files = [
            f for f in audio_files
            if (current_time - f.stat().st_mtime) < 300  # 5 minutes
        ]
        
        # Sort by modification time (most recent first)
        recent_audio_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        
        print(f"\nMatching {len(recent_audio_files)} recently downloaded files to {len(tracks)} requested tracks...")
        
        # Try to match each track to a downloaded file
        for track in tracks:
            matched = False
            
            # Try to find a file that matches this track
            track_title_lower = track.title.lower()
            track_artist_lower = track.artist.lower()
            
            # Remove common punctuation for better matching
            track_title_clean = track_title_lower.replace('(', '').replace(')', '').replace('-', ' ')
            track_artist_clean = track_artist_lower.replace('(', '').replace(')', '').replace('-', ' ')
            
            for audio_file in recent_audio_files:
                file_name_lower = audio_file.stem.lower()
                file_name_clean = file_name_lower.replace('(', '').replace(')', '').replace('-', ' ')
                
                # Check if both title and artist are in the filename
                if track_title_clean in file_name_clean and track_artist_clean in file_name_clean:
                    results.append(DownloadResult(
                        track=track,
                        success=True,
                        file_path=str(audio_file),
                        quality=audio_file.suffix[1:]  # Extension without dot
                    ))
                    matched = True
                    recent_audio_files.remove(audio_file)  # Don't match this file again
                    break
            
            if not matched:
                # Check if file was downloaded but with slightly different name
                # More lenient matching - just check title OR artist
                for audio_file in recent_audio_files:
                    file_name_lower = audio_file.stem.lower()
                    file_name_clean = file_name_lower.replace('(', '').replace(')', '').replace('-', ' ')
                    
                    if track_title_clean in file_name_clean or track_artist_clean in file_name_clean:
                        results.append(DownloadResult(
                            track=track,
                            success=True,
                            file_path=str(audio_file),
                            quality=audio_file.suffix[1:]
                        ))
                        matched = True
                        recent_audio_files.remove(audio_file)
                        break
            
            if not matched:
                results.append(DownloadResult(
                    track=track,
                    success=False,
                    error_message="Track not found on Soulseek or download failed"
                ))
        
        return results
    
    def __repr__(self) -> str:
        """String representation."""
        return f"SoulseekClient(binary={self.config.slsk_batchdl_path})"
