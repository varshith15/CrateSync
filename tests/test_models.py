"""Tests for data models."""

import pytest
from datetime import datetime

from cratesync.models import Track, Playlist, DownloadResult


class TestTrack:
    """Test Track model."""
    
    def test_track_creation(self):
        """Test creating a track."""
        track = Track(
            title="Test Song",
            artist="Test Artist",
            album="Test Album",
            duration_ms=180000,
            source="spotify"
        )
        
        assert track.title == "Test Song"
        assert track.artist == "Test Artist"
        assert track.album == "Test Album"
        assert track.duration_ms == 180000
        assert track.source == "spotify"
    
    def test_to_filename(self):
        """Test filename generation."""
        track = Track(
            title="Test Song",
            artist="Test Artist"
        )
        
        filename = track.to_filename()
        assert filename == "Test Song - Test Artist.mp3"
        
        # Test with custom extension
        filename_wav = track.to_filename("wav")
        assert filename_wav == "Test Song - Test Artist.wav"
    
    def test_to_filename_sanitization(self):
        """Test filename sanitization."""
        track = Track(
            title="Test: Song / Mix",
            artist="Artist * Name?"
        )
        
        filename = track.to_filename()
        # Should replace illegal characters
        assert "/" not in filename
        assert ":" not in filename
        assert "*" not in filename
        assert "?" not in filename
    
    def test_to_search_query(self):
        """Test search query generation."""
        track = Track(
            title="Test Song (Original Mix)",
            artist="Test Artist"
        )
        
        query = track.to_search_query()
        # Should remove parentheses
        assert "(" not in query
        assert ")" not in query
        assert "Test Artist" in query
        assert "Test Song" in query
    
    def test_get_normalized_key(self):
        """Test normalized key for duplicate detection."""
        track1 = Track(title="Test Song!", artist="Test Artist?")
        track2 = Track(title="test song", artist="test artist")
        
        # Should produce same normalized key
        assert track1.get_normalized_key() == track2.get_normalized_key()
    
    def test_track_str_representation(self):
        """Test string representation."""
        track = Track(title="Test Song", artist="Test Artist")
        assert str(track) == "Test Artist - Test Song"


class TestPlaylist:
    """Test Playlist model."""
    
    def test_playlist_creation(self):
        """Test creating a playlist."""
        tracks = [
            Track(title="Song 1", artist="Artist 1"),
            Track(title="Song 2", artist="Artist 2")
        ]
        
        playlist = Playlist(
            name="Test Playlist",
            source="spotify",
            url="https://test.com",
            tracks=tracks
        )
        
        assert playlist.name == "Test Playlist"
        assert playlist.source == "spotify"
        assert len(playlist) == 2
        assert len(playlist.tracks) == 2
    
    def test_playlist_str_representation(self):
        """Test string representation."""
        tracks = [Track(title=f"Song {i}", artist=f"Artist {i}") for i in range(5)]
        playlist = Playlist(
            name="Test Playlist",
            source="spotify",
            url="https://test.com",
            tracks=tracks
        )
        
        assert str(playlist) == "Test Playlist (5 tracks)"


class TestDownloadResult:
    """Test DownloadResult model."""
    
    def test_download_result_success(self):
        """Test successful download result."""
        track = Track(title="Test Song", artist="Test Artist")
        result = DownloadResult(
            track=track,
            success=True,
            file_path="/path/to/song.mp3",
            quality="320kbps"
        )
        
        assert result.success is True
        assert result.file_path == "/path/to/song.mp3"
        assert result.quality == "320kbps"
        assert result.skipped is False
    
    def test_download_result_failure(self):
        """Test failed download result."""
        track = Track(title="Test Song", artist="Test Artist")
        result = DownloadResult(
            track=track,
            success=False,
            error_message="File not found"
        )
        
        assert result.success is False
        assert result.error_message == "File not found"
    
    def test_download_result_skipped(self):
        """Test skipped download result."""
        track = Track(title="Test Song", artist="Test Artist")
        result = DownloadResult(
            track=track,
            success=False,
            skipped=True,
            skip_reason="Already downloaded"
        )
        
        assert result.skipped is True
        assert result.skip_reason == "Already downloaded"
    
    def test_to_dict(self):
        """Test conversion to dictionary."""
        track = Track(
            title="Test Song",
            artist="Test Artist",
            album="Test Album",
            source="spotify",
            source_id="spotify:track:123"
        )
        result = DownloadResult(
            track=track,
            success=True,
            file_path="/path/to/song.mp3",
            quality="320kbps"
        )
        
        data = result.to_dict()
        
        assert data["title"] == "Test Song"
        assert data["artist"] == "Test Artist"
        assert data["album"] == "Test Album"
        assert data["success"] is True
        assert data["quality"] == "320kbps"
        assert "downloaded_at" in data
    
    def test_from_dict(self):
        """Test creation from dictionary."""
        data = {
            "title": "Test Song",
            "artist": "Test Artist",
            "album": "Test Album",
            "source": "spotify",
            "source_id": "spotify:track:123",
            "success": True,
            "file_path": "/path/to/song.mp3",
            "quality": "320kbps",
            "downloaded_at": datetime.now().isoformat()
        }
        
        result = DownloadResult.from_dict(data)
        
        assert result.track.title == "Test Song"
        assert result.track.artist == "Test Artist"
        assert result.success is True
        assert result.quality == "320kbps"

