"""Download history tracking and duplicate detection."""

import json
import os
from pathlib import Path
from typing import Optional, List
from datetime import datetime

from cratesync.models import Track, DownloadResult


class DownloadHistory:
    """Manages download history and duplicate detection."""
    
    def __init__(self, history_file: Optional[str] = None):
        """
        Initialize download history.
        
        Args:
            history_file: Path to history JSON file. If None, uses downloads/history.json
        """
        if history_file is None:
            # Default to downloads/history.json
            history_file = Path("downloads") / "history.json"
        
        self.history_file = Path(history_file)
        self.history: List[dict] = self._load_history()
    
    def _load_history(self) -> List[dict]:
        """Load history from JSON file."""
        if self.history_file.exists():
            try:
                with open(self.history_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return data.get("tracks", [])
            except Exception as e:
                print(f"Warning: Could not load history from {self.history_file}: {e}")
                return []
        
        return []
    
    def _save_history(self) -> None:
        """Save history to JSON file."""
        try:
            # Create directory if it doesn't exist
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                "tracks": self.history,
                "last_updated": datetime.now().isoformat(),
            }
            
            with open(self.history_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        
        except Exception as e:
            print(f"Error saving history: {e}")
    
    def is_downloaded(self, track: Track) -> tuple[bool, Optional[dict]]:
        """
        Check if track has already been downloaded.
        
        Uses multiple matching strategies:
        1. Exact match by source_id (Spotify URI)
        2. Fuzzy match by normalized title + artist
        3. File existence check
        
        Args:
            track: Track to check
        
        Returns:
            Tuple of (is_downloaded, history_entry)
        """
        # Strategy 1: Exact match by source_id
        if track.source_id:
            for entry in self.history:
                if entry.get("source_id") == track.source_id:
                    return True, entry
        
        # Strategy 2: Fuzzy match by normalized key
        normalized_key = track.get_normalized_key()
        
        for entry in self.history:
            # Reconstruct track from history entry
            hist_track = Track(
                title=entry.get("title", ""),
                artist=entry.get("artist", ""),
            )
            
            if hist_track.get_normalized_key() == normalized_key:
                return True, entry
        
        # Strategy 3: File existence check
        # Check if file exists in download directory
        for entry in self.history:
            file_path = entry.get("file_path")
            if file_path and os.path.exists(file_path):
                # Check if filename matches
                hist_track = Track(
                    title=entry.get("title", ""),
                    artist=entry.get("artist", ""),
                )
                
                if hist_track.get_normalized_key() == normalized_key:
                    return True, entry
        
        return False, None
    
    def add_download(self, result: DownloadResult) -> None:
        """
        Add a download result to history.
        
        Args:
            result: DownloadResult to add
        """
        entry = result.to_dict()
        self.history.append(entry)
        self._save_history()
    
    def get_stats(self) -> dict:
        """
        Get download statistics.
        
        Returns:
            Dictionary with stats
        """
        total = len(self.history)
        successful = sum(1 for entry in self.history if entry.get("success", False))
        skipped = sum(1 for entry in self.history if entry.get("skipped", False))
        failed = total - successful - skipped
        
        # Quality breakdown
        quality_counts = {}
        for entry in self.history:
            if entry.get("success"):
                quality = entry.get("quality", "unknown")
                quality_counts[quality] = quality_counts.get(quality, 0) + 1
        
        return {
            "total": total,
            "successful": successful,
            "skipped": skipped,
            "failed": failed,
            "quality_breakdown": quality_counts,
        }
    
    def get_recent(self, limit: int = 10) -> List[dict]:
        """
        Get most recent downloads.
        
        Args:
            limit: Maximum number of entries to return
        
        Returns:
            List of recent history entries
        """
        # Sort by downloaded_at (most recent first)
        sorted_history = sorted(
            self.history,
            key=lambda x: x.get("downloaded_at", ""),
            reverse=True
        )
        
        return sorted_history[:limit]
    
    def clear_history(self) -> None:
        """Clear all download history."""
        self.history = []
        self._save_history()
        print(f"History cleared: {self.history_file}")
    
    def remove_failed(self) -> int:
        """
        Remove failed downloads from history.
        
        Returns:
            Number of entries removed
        """
        original_count = len(self.history)
        self.history = [
            entry for entry in self.history
            if entry.get("success", False) or entry.get("skipped", False)
        ]
        removed = original_count - len(self.history)
        
        if removed > 0:
            self._save_history()
        
        return removed
    
    def __len__(self) -> int:
        """Return number of entries in history."""
        return len(self.history)
    
    def __repr__(self) -> str:
        """String representation."""
        return f"DownloadHistory(entries={len(self.history)}, file={self.history_file})"

