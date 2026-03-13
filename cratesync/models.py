"""Data models for CrateSync."""

from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime
import re


@dataclass
class Track:
    """Represents a music track with metadata."""
    
    title: str
    artist: str
    album: Optional[str] = None
    duration_ms: Optional[int] = None
    source: str = "unknown"  # "spotify" or "beatport"
    source_id: Optional[str] = None
    bpm: Optional[int] = None
    key: Optional[str] = None
    remix_info: Optional[str] = None
    
    def to_filename(self, extension: str = "mp3") -> str:
        """
        Format track as filename: 'Title - Artist.mp3'
        Sanitizes special characters for filesystem compatibility.
        """
        # Sanitize title and artist
        safe_title = self._sanitize_filename(self.title)
        safe_artist = self._sanitize_filename(self.artist)
        
        return f"{safe_title} - {safe_artist}.{extension}"
    
    def to_search_query(self) -> str:
        """
        Optimize track metadata for Soulseek search.
        Removes parentheses and special characters for better matching.
        """
        # Remove parentheses and brackets (e.g., "(Original Mix)" -> "Original Mix")
        query = f"{self.artist} {self.title}"
        
        # Remove parentheses but keep the content
        query = re.sub(r'[()]', ' ', query)
        query = re.sub(r'[\[\]]', ' ', query)
        
        # Clean up multiple spaces
        query = ' '.join(query.split())
        
        return query
    
    def get_normalized_key(self) -> str:
        """
        Get normalized key for duplicate detection.
        Lowercase, remove special chars, strip whitespace.
        """
        title = re.sub(r'[^\w\s]', '', self.title.lower())
        artist = re.sub(r'[^\w\s]', '', self.artist.lower())
        return f"{title}_{artist}".strip()
    
    @staticmethod
    def _sanitize_filename(text: str) -> str:
        """Remove or replace characters that are illegal in filenames."""
        # Replace illegal characters with safe alternatives
        replacements = {
            '/': '-',
            '\\': '-',
            ':': '-',
            '*': '',
            '?': '',
            '"': "'",
            '<': '',
            '>': '',
            '|': '-',
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        # Remove leading/trailing dots and spaces
        text = text.strip('. ')
        
        return text
    
    def __str__(self) -> str:
        """String representation of the track."""
        return f"{self.artist} - {self.title}"


@dataclass
class DownloadResult:
    """Represents the result of a download attempt."""
    
    track: Track
    success: bool
    file_path: Optional[str] = None
    quality: Optional[str] = None  # "320kbps", "wav", etc.
    error_message: Optional[str] = None
    downloaded_at: datetime = field(default_factory=datetime.now)
    skipped: bool = False
    skip_reason: Optional[str] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "title": self.track.title,
            "artist": self.track.artist,
            "album": self.track.album,
            "source": self.track.source,
            "source_id": self.track.source_id,
            "success": self.success,
            "file_path": self.file_path,
            "quality": self.quality,
            "error_message": self.error_message,
            "downloaded_at": self.downloaded_at.isoformat(),
            "skipped": self.skipped,
            "skip_reason": self.skip_reason,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> 'DownloadResult':
        """Create DownloadResult from dictionary."""
        track = Track(
            title=data["title"],
            artist=data["artist"],
            album=data.get("album"),
            source=data.get("source", "unknown"),
            source_id=data.get("source_id"),
        )
        
        return cls(
            track=track,
            success=data["success"],
            file_path=data.get("file_path"),
            quality=data.get("quality"),
            error_message=data.get("error_message"),
            downloaded_at=datetime.fromisoformat(data["downloaded_at"]),
            skipped=data.get("skipped", False),
            skip_reason=data.get("skip_reason"),
        )


@dataclass
class Playlist:
    """Represents a playlist from Spotify or Beatport."""
    
    name: str
    source: str  # "spotify" or "beatport"
    url: str
    tracks: list[Track] = field(default_factory=list)
    
    def __len__(self) -> int:
        """Return number of tracks in playlist."""
        return len(self.tracks)
    
    def __str__(self) -> str:
        """String representation of the playlist."""
        return f"{self.name} ({len(self.tracks)} tracks)"

