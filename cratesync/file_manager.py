"""File management, naming, and ID3 tagging."""

import os
from pathlib import Path
from typing import Optional, Tuple
from mutagen.mp3 import MP3
from mutagen.wave import WAVE
from mutagen.id3 import ID3, TIT2, TPE1, TALB, TBPM, TKEY
from mutagen import File as MutagenFile

from cratesync.models import Track


class FileManager:
    """Manages file operations, naming, and metadata tagging."""
    
    QUALITY_THRESHOLDS = {
        "320kbps": 320000,  # 320 kbps in bps
        "256kbps": 256000,
        "192kbps": 192000,
        "128kbps": 128000,
    }
    
    def __init__(self, download_dir: Optional[Path] = None):
        """
        Initialize file manager.
        
        Args:
            download_dir: Directory for downloads. If None, uses ./downloads
        """
        self.download_dir = download_dir or Path("downloads")
        self.download_dir.mkdir(parents=True, exist_ok=True)
    
    def get_file_path(self, track: Track, extension: str = "mp3") -> Path:
        """
        Get full file path for a track.
        
        Args:
            track: Track to get path for
            extension: File extension (mp3, wav, etc.)
        
        Returns:
            Full path to file
        """
        filename = track.to_filename(extension)
        return self.download_dir / filename
    
    def file_exists(self, track: Track) -> Tuple[bool, Optional[Path]]:
        """
        Check if file already exists for this track.
        
        Checks for both .mp3 and .wav extensions.
        
        Args:
            track: Track to check
        
        Returns:
            Tuple of (exists, path)
        """
        for ext in ["mp3", "wav", "flac"]:
            file_path = self.get_file_path(track, ext)
            if file_path.exists():
                return True, file_path
        
        return False, None
    
    def validate_quality(self, file_path: Path) -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Validate audio file quality.
        
        Args:
            file_path: Path to audio file
        
        Returns:
            Tuple of (is_valid, quality_string, error_message)
        """
        try:
            audio = MutagenFile(file_path)
            
            if audio is None:
                return False, None, "Could not read audio file"
            
            # Check if it's a WAV file (always acceptable)
            if isinstance(audio, WAVE):
                return True, "wav", None
            
            # For MP3 files, check bitrate
            if isinstance(audio, MP3):
                bitrate = audio.info.bitrate
                
                # Check if it meets 320kbps standard
                if bitrate >= self.QUALITY_THRESHOLDS["320kbps"]:
                    return True, "320kbps", None
                elif bitrate >= self.QUALITY_THRESHOLDS["256kbps"]:
                    return True, f"{bitrate // 1000}kbps", f"Warning: Below 320kbps standard"
                else:
                    return False, f"{bitrate // 1000}kbps", f"Quality too low: {bitrate // 1000}kbps (minimum 320kbps)"
            
            # Unknown format
            return True, "unknown", "Unknown audio format"
        
        except Exception as e:
            return False, None, f"Error validating file: {e}"
    
    def write_id3_tags(self, file_path: Path, track: Track) -> bool:
        """
        Write ID3 tags to audio file.
        
        Args:
            file_path: Path to audio file
            track: Track with metadata
        
        Returns:
            True if successful, False otherwise
        """
        try:
            audio = MutagenFile(file_path)
            
            if audio is None:
                print(f"Warning: Could not load file for tagging: {file_path}")
                return False
            
            # Handle MP3 files
            if isinstance(audio, MP3):
                # Add ID3 tag if it doesn't exist
                if audio.tags is None:
                    audio.add_tags()
                
                # Set basic tags
                audio.tags.add(TIT2(encoding=3, text=track.title))
                audio.tags.add(TPE1(encoding=3, text=track.artist))
                
                if track.album:
                    audio.tags.add(TALB(encoding=3, text=track.album))
                
                if track.bpm:
                    audio.tags.add(TBPM(encoding=3, text=str(track.bpm)))
                
                if track.key:
                    audio.tags.add(TKEY(encoding=3, text=track.key))
                
                audio.save()
                return True
            
            # Handle WAV files (limited tag support)
            elif isinstance(audio, WAVE):
                # WAV files have limited tag support
                # Try to set basic info if possible
                if hasattr(audio, 'tags') and audio.tags is not None:
                    audio.tags.add(TIT2(encoding=3, text=track.title))
                    audio.tags.add(TPE1(encoding=3, text=track.artist))
                    audio.save()
                
                return True
            
            else:
                print(f"Warning: Unsupported audio format for tagging: {file_path}")
                return False
        
        except Exception as e:
            print(f"Error writing ID3 tags to {file_path}: {e}")
            return False
    
    def rename_file(self, old_path: Path, track: Track) -> Optional[Path]:
        """
        Rename file to match track naming convention.
        
        Args:
            old_path: Current file path
            track: Track with correct metadata
        
        Returns:
            New file path if successful, None otherwise
        """
        try:
            extension = old_path.suffix.lstrip('.')
            new_path = self.get_file_path(track, extension)
            
            # Don't rename if already correct
            if old_path == new_path:
                return old_path
            
            # Rename the file
            old_path.rename(new_path)
            return new_path
        
        except Exception as e:
            print(f"Error renaming file {old_path}: {e}")
            return None
    
    def cleanup_file(self, file_path: Path) -> bool:
        """
        Delete a file (e.g., low quality file).
        
        Args:
            file_path: Path to file to delete
        
        Returns:
            True if successful, False otherwise
        """
        try:
            if file_path.exists():
                file_path.unlink()
                return True
            return False
        except Exception as e:
            print(f"Error deleting file {file_path}: {e}")
            return False
    
    def get_file_info(self, file_path: Path) -> dict:
        """
        Get detailed information about an audio file.
        
        Args:
            file_path: Path to audio file
        
        Returns:
            Dictionary with file information
        """
        try:
            audio = MutagenFile(file_path)
            
            if audio is None:
                return {"error": "Could not read file"}
            
            info = {
                "path": str(file_path),
                "size": file_path.stat().st_size,
                "format": type(audio).__name__,
            }
            
            # Add audio-specific info
            if hasattr(audio.info, 'bitrate'):
                info["bitrate"] = audio.info.bitrate
                info["bitrate_str"] = f"{audio.info.bitrate // 1000}kbps"
            
            if hasattr(audio.info, 'length'):
                info["duration"] = audio.info.length
            
            if hasattr(audio.info, 'sample_rate'):
                info["sample_rate"] = audio.info.sample_rate
            
            # Add tag info if available
            if hasattr(audio, 'tags') and audio.tags:
                info["tags"] = {
                    "title": str(audio.tags.get("TIT2", "")),
                    "artist": str(audio.tags.get("TPE1", "")),
                    "album": str(audio.tags.get("TALB", "")),
                }
            
            return info
        
        except Exception as e:
            return {"error": str(e)}
    
    def __repr__(self) -> str:
        """String representation."""
        return f"FileManager(download_dir={self.download_dir})"

