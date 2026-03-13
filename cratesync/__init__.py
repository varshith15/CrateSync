"""
CrateSync - Automated DJ Library Downloader

Downloads high-quality tracks (320kbps MP3 or WAV) from Spotify/Beatport playlists
via Soulseek, with proper formatting for Rekordbox.

No Spotify API credentials required!
"""

__version__ = "0.1.0"
__author__ = "CrateSync Team"

from cratesync.models import Track, DownloadResult

__all__ = ["Track", "DownloadResult"]

