"""Tests for Spotify fetcher using SpotAPI."""

import pytest
from unittest.mock import Mock, patch

from cratesync.spotify_fetcher import SpotifyFetcher
from cratesync.models import Track


class TestSpotifyFetcher:
    """Test SpotifyFetcher class."""
    
    def test_extract_playlist_id_from_url(self):
        """Test extracting playlist ID from URL."""
        fetcher = SpotifyFetcher()
        
        # Test standard URL
        url1 = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
        assert fetcher.extract_playlist_id(url1) == "37i9dQZF1DXcBWIGoYBM5M"
        
        # Test URI format
        url2 = "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M"
        assert fetcher.extract_playlist_id(url2) == "37i9dQZF1DXcBWIGoYBM5M"
    
    def test_extract_track_id_from_url(self):
        """Test extracting track ID from URL."""
        fetcher = SpotifyFetcher()
        
        # Test standard URL
        url1 = "https://open.spotify.com/track/6rqhFgbbKwnb9MLmUQDhG6"
        assert fetcher.extract_track_id(url1) == "6rqhFgbbKwnb9MLmUQDhG6"
        
        # Test URI format
        url2 = "spotify:track:6rqhFgbbKwnb9MLmUQDhG6"
        assert fetcher.extract_track_id(url2) == "6rqhFgbbKwnb9MLmUQDhG6"
    
    @patch('cratesync.spotify_fetcher.SpotifyFetcher.__init__', return_value=None)
    def test_convert_track(self, mock_init):
        """Test converting SpotAPI track data to Track object."""
        fetcher = SpotifyFetcher()
        
        # Mock track data
        track_data = {
            'name': 'Test Track',
            'artists': [{'name': 'Test Artist'}],
            'album': {'name': 'Test Album'},
            'duration_ms': 180000,
            'id': 'test123'
        }
        
        track = fetcher._convert_track(track_data)
        
        assert track is not None
        assert track.title == 'Test Track'
        assert track.artist == 'Test Artist'
        assert track.album == 'Test Album'
        assert track.duration_ms == 180000
        assert track.source_id == 'spotify:track:test123'


class TestSpotifyFetcherIntegration:
    """Integration tests for Spotify fetcher with real API calls."""
    
    @pytest.mark.integration
    def test_fetch_real_playlist(self, spotify_test_url):
        """
        Test fetching real Spotify playlist.
        
        Uses the test URL provided by user:
        https://open.spotify.com/playlist/5ipQ1JZVePnGi1So7stpEE
        
        This is an INTEGRATION test - it makes real API calls.
        Run with: pytest -m integration tests/test_spotify_fetcher.py::TestSpotifyFetcherIntegration::test_fetch_real_playlist
        """
        try:
            fetcher = SpotifyFetcher()
            playlist = fetcher.fetch_playlist(spotify_test_url)
            
            # Basic assertions
            assert playlist is not None
            assert playlist.name != ""
            assert len(playlist.tracks) > 0
            assert playlist.source == "spotify"
            
            # Check first track has required fields
            first_track = playlist.tracks[0]
            assert first_track.title != ""
            assert first_track.artist != ""
            assert isinstance(first_track, Track)
            
            # Print results for manual verification
            print(f"\n✓ Successfully fetched playlist: {playlist.name}")
            print(f"✓ Found {len(playlist.tracks)} tracks")
            print(f"\nFirst 3 tracks:")
            for i, track in enumerate(playlist.tracks[:3], 1):
                print(f"{i}. {track.artist} - {track.title}")
                if track.album:
                    print(f"   Album: {track.album}")
                if track.duration_ms:
                    duration_min = track.duration_ms // 60000
                    duration_sec = (track.duration_ms % 60000) // 1000
                    print(f"   Duration: {duration_min}:{duration_sec:02d}")
        
        except ImportError as e:
            pytest.skip(f"SpotAPI not installed: {e}")
        except Exception as e:
            pytest.fail(f"Failed to fetch playlist: {e}")
    
    @pytest.mark.integration
    @pytest.mark.skip(reason="Track search not yet implemented with spotapi")
    def test_fetch_single_track(self):
        """
        Test fetching a single track.
        
        Tests with Amelie Lens - Bells & Whistles (well-known techno track)
        
        Run with: pytest -m integration tests/test_spotify_fetcher.py::TestSpotifyFetcherIntegration::test_fetch_single_track
        """
        try:
            fetcher = SpotifyFetcher()
            
            # Search for the track first (since we don't have exact ID)
            tracks = fetcher.search_tracks("Amelie Lens Bells Whistles", limit=5)
            
            assert len(tracks) > 0, "Should find at least one track"
            
            # Check first result
            track = tracks[0]
            assert "Amelie Lens" in track.artist or "amelie" in track.artist.lower()
            assert track.title != ""
            
            print(f"\n✓ Found track: {track.artist} - {track.title}")
            if track.album:
                print(f"✓ Album: {track.album}")
            if track.duration_ms:
                duration_min = track.duration_ms // 60000
                duration_sec = (track.duration_ms % 60000) // 1000
                print(f"✓ Duration: {duration_min}:{duration_sec:02d}")
        
        except ImportError as e:
            pytest.skip(f"SpotAPI not installed: {e}")
        except Exception as e:
            pytest.fail(f"Failed to fetch track: {e}")
    
    @pytest.mark.integration
    def test_playlist_duplicate_check(self, spotify_test_url):
        """
        Test that fetching the same playlist twice returns same tracks.
        
        Run with: pytest -m integration tests/test_spotify_fetcher.py::TestSpotifyFetcherIntegration::test_playlist_duplicate_check
        """
        try:
            fetcher = SpotifyFetcher()
            
            # Fetch twice
            playlist1 = fetcher.fetch_playlist(spotify_test_url)
            playlist2 = fetcher.fetch_playlist(spotify_test_url)
            
            # Should have same number of tracks
            assert len(playlist1.tracks) == len(playlist2.tracks)
            
            # Should have same track names
            titles1 = [t.title for t in playlist1.tracks]
            titles2 = [t.title for t in playlist2.tracks]
            assert titles1 == titles2
            
            print(f"\n✓ Consistency check passed: {len(playlist1.tracks)} tracks")
        
        except ImportError as e:
            pytest.skip(f"SpotAPI not installed: {e}")
        except Exception as e:
            pytest.fail(f"Failed consistency check: {e}")


# To run only Spotify tests:
# pytest tests/test_spotify_fetcher.py -v

# To run only integration tests:
# pytest -m integration tests/test_spotify_fetcher.py -v

# To run only unit tests (fast):
# pytest -m "not integration" tests/test_spotify_fetcher.py -v

