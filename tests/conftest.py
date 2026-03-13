"""Pytest configuration and shared fixtures."""

import pytest
import tempfile
import json
from pathlib import Path

from cratesync.models import Track, Playlist
from cratesync.config import Config


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def test_config(temp_dir):
    """Create a test configuration."""
    config_path = temp_dir / "test_config.yaml"
    config = Config(str(config_path))
    config.set("download.directory", str(temp_dir / "downloads"))
    config.set("download.preferred_quality", ["320", "wav"])
    
    # Load credentials from real config if available
    try:
        from cratesync.config import get_config
        real_config = get_config()
        if real_config.soulseek_username:
            config.set("soulseek.username", real_config.soulseek_username)
        if real_config.soulseek_password:
            config.set("soulseek.password", real_config.soulseek_password)
        # Also copy the binary path
        config.set("soulseek.slsk_batchdl_path", real_config.slsk_batchdl_path)
    except:
        pass
        
    config.save()
    return config


@pytest.fixture
def sample_track():
    """Create a sample track for testing."""
    return Track(
        title="Bells & Whistles",
        artist="Amelie Lens",
        album="Exhale",
        duration_ms=367000,  # 6:07
        source="spotify",
        source_id="spotify:track:test123",
        bpm=135,
        key="Am"
    )


@pytest.fixture
def sample_playlist(sample_track):
    """Create a sample playlist for testing."""
    return Playlist(
        name="Test Techno Playlist",
        source="spotify",
        url="https://open.spotify.com/playlist/test123",
        tracks=[sample_track]
    )


@pytest.fixture
def techno_test_track():
    """Well-known techno track for testing downloads."""
    return Track(
        title="The Bells",
        artist="Jeff Mills",
        album="The Bells",
        duration_ms=289000,  # 4:49 - standard version length for better matching
        source="test",
        # Removed bpm and key to avoid restrictive searching if sldl uses them
    )


# Test URLs provided by user
SPOTIFY_TEST_URL = "https://open.spotify.com/playlist/5ipQ1JZVePnGi1So7stpEE"
BEATPORT_TEST_URL = "https://www.beatport.com/playlists/share/6358689"


@pytest.fixture
def spotify_test_url():
    """Spotify test playlist URL provided by user."""
    return SPOTIFY_TEST_URL


@pytest.fixture
def beatport_test_url():
    """Beatport test playlist URL provided by user."""
    return BEATPORT_TEST_URL

