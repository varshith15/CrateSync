"""Tests for Beatport scraper."""

import pytest
from unittest.mock import Mock, patch
import responses

from cratesync.beatport_scraper import BeatportScraper
from cratesync.models import Track


class TestBeatportScraper:
    """Test BeatportScraper class."""
    
    def test_extract_playlist_id(self):
        """Test extracting playlist ID from URL."""
        scraper = BeatportScraper()
        
        # Test standard URL
        url = "https://www.beatport.com/playlist/my-playlist/123456"
        assert scraper.extract_playlist_id(url) == "123456"
    
    @responses.activate
    def test_fetch_playlist_with_mock(self):
        """Test fetching playlist with mocked HTML response."""
        scraper = BeatportScraper()
        
        # Mock HTML response with __NEXT_DATA__ structure
        import json
        mock_data = {
            "props": {
                "pageProps": {
                    "dehydratedState": {
                        "queries": [
                            {
                                "queryKey": ["catalog-playlist-123"],
                                "state": {
                                    "data": {
                                        "name": "Test Techno Playlist",
                                        "id": 123
                                    }
                                }
                            },
                            {
                                "queryKey": ["catalog-playlist-123-page=1&per_page=25"],
                                "state": {
                                    "data": {
                                        "results": [
                                            {
                                                "track": {
                                                    "name": "Test Track",
                                                    "artists": [{"name": "Test Artist"}],
                                                    "mix_name": "Original Mix",
                                                    "bpm": 135,
                                                    "key": {"name": "Am"},
                                                    "remixers": []
                                                }
                                            }
                                        ]
                                    }
                                }
                            }
                        ]
                    }
                }
            }
        }
        
        mock_html = f"""
        <html>
            <head><title>Test Playlist</title></head>
            <body>
                <script id="__NEXT_DATA__" type="application/json">{json.dumps(mock_data)}</script>
            </body>
        </html>
        """
        
        url = "https://www.beatport.com/playlist/test/123"
        responses.add(responses.GET, url, body=mock_html, status=200)
        
        # Should successfully parse the mock data
        playlist = scraper.fetch_playlist(url)
        assert playlist.source == "beatport"
        assert playlist.name == "Test Techno Playlist"
        assert len(playlist.tracks) == 1
        assert playlist.tracks[0].title == "Test Track"
        assert playlist.tracks[0].artist == "Test Artist"
        assert playlist.tracks[0].bpm == 135


class TestBeatportScraperIntegration:
    """Integration tests for Beatport scraper with real web scraping."""
    
    @pytest.mark.integration
    @pytest.mark.slow
    def test_fetch_real_beatport_playlist(self, beatport_test_url):
        """
        Test fetching real Beatport playlist.
        
        Uses the test URL provided by user:
        https://www.beatport.com/playlists/share/6358689
        
        This is an INTEGRATION test - it makes real HTTP requests.
        Run with: pytest -m integration tests/test_beatport_scraper.py::TestBeatportScraperIntegration::test_fetch_real_beatport_playlist
        
        NOTE: This may fail if Beatport changes their HTML structure.
        If it fails, use Soundiiz to export the playlist as CSV.
        """
        scraper = BeatportScraper()
        
        try:
            playlist = scraper.fetch_playlist(beatport_test_url)
            
            # Basic assertions
            assert playlist is not None
            assert playlist.source == "beatport"
            assert len(playlist.tracks) > 0, "Should have at least one track"
            
            # Check first track
            first_track = playlist.tracks[0]
            assert first_track.title != ""
            assert first_track.artist != ""
            assert isinstance(first_track, Track)
            
            # Print results
            print(f"\n✓ Successfully fetched playlist: {playlist.name}")
            print(f"✓ Found {len(playlist.tracks)} tracks")
            print(f"\nFirst 3 tracks:")
            for i, track in enumerate(playlist.tracks[:3], 1):
                print(f"{i}. {track.artist} - {track.title}")
                if track.bpm:
                    print(f"   BPM: {track.bpm}")
                if track.key:
                    print(f"   Key: {track.key}")
        
        except Exception as e:
            error_msg = str(e)
            
            # If scraping fails, provide helpful message
            if "Could not extract" in error_msg or "structure" in error_msg.lower():
                pytest.skip(
                    f"Beatport scraping failed (HTML structure may have changed): {error_msg}\n"
                    "Consider using Soundiiz to export the playlist as CSV."
                )
            else:
                pytest.fail(f"Unexpected error: {e}")
    
    @pytest.mark.integration
    def test_beatport_session_headers(self):
        """Test that scraper has proper headers."""
        scraper = BeatportScraper()
        
        assert 'User-Agent' in scraper.session.headers
        assert 'Mozilla' in scraper.session.headers['User-Agent']
        
        print("\n✓ User-Agent configured correctly")


class TestBeatportScraperManual:
    """Manual tests for Beatport - for development/debugging."""
    
    @pytest.mark.manual
    def test_parse_sample_beatport_html(self):
        """
        Manual test for parsing Beatport HTML.
        
        This test is for development - helps debug HTML parsing.
        Run with: pytest -m manual tests/test_beatport_scraper.py::TestBeatportScraperManual
        """
        # This would contain actual Beatport HTML structure
        # for development and debugging purposes
        pytest.skip("Manual test - used for development only")


# To run only Beatport tests:
# pytest tests/test_beatport_scraper.py -v

# To run only integration tests (may be slow):
# pytest -m integration tests/test_beatport_scraper.py -v

# To run only unit tests (fast):
# pytest -m "not integration and not slow" tests/test_beatport_scraper.py -v

