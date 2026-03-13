"""Tests for download functionality (Soulseek client)."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from cratesync.soulseek_client import SoulseekClient
from cratesync.file_manager import FileManager
from cratesync.config import Config
from cratesync.models import Track, DownloadResult


class TestSoulseekClient:
    """Test SoulseekClient class."""
    
    def test_client_initialization(self, test_config, temp_dir):
        """Test SoulseekClient initialization."""
        file_manager = FileManager(temp_dir)
        
        # Test with valid slsk-batchdl path
        client = SoulseekClient(test_config, file_manager)
        
        assert client.config == test_config
        assert client.file_manager == file_manager
        
        # Verify the client can access configuration
        assert client.config.soulseek_username
        assert client.config.soulseek_password
    
    def test_check_slsk_installed(self, temp_dir):
        """Test checking if slsk-batchdl is installed."""
        from cratesync.config import Config
        
        file_manager = FileManager(temp_dir)
        
        # Create a config with invalid path
        config_path = temp_dir / "bad_config.yaml"
        bad_config = Config(str(config_path))
        bad_config.set("soulseek.slsk_batchdl_path", "/nonexistent/path/to/sldl")
        bad_config.set("download.directory", str(temp_dir / "downloads"))
        bad_config.save()
        
        # Test that client raises error when slsk-batchdl binary not found
        # and it's also not in PATH
        with patch('cratesync.soulseek_client.shutil.which', return_value=None):
            with pytest.raises(RuntimeError, match="slsk-batchdl binary not found"):
                client = SoulseekClient(bad_config, file_manager)


class TestDownloadWorkflow:
    """Test complete download workflow."""
    
    @pytest.mark.integration
    @pytest.mark.manual
    def test_download_techno_track(self, techno_test_track, test_config, temp_dir):
        """
        Integration test for downloading Amelie Lens - Bells & Whistles.
        
        This is a MANUAL test that requires:
        1. slsk-batchdl to be installed and configured
        2. Active Soulseek account with shared files
        3. Network connectivity
        
        Run ONLY when you have slsk-batchdl set up:
        pytest -m manual tests/test_download.py::TestDownloadWorkflow::test_download_techno_track
        
        IMPORTANT: This will attempt a real download!
        """
        # pytest.skip(
        #     "Manual test - requires slsk-batchdl installation and configuration.\n"
        #     "To run this test:\n"
        #     "1. Install slsk-batchdl (not available via pip - check GitHub)\n"
        #     "2. Configure Soulseek credentials\n"
        #     "3. Set up file sharing\n"
        #     "4. Run: pytest -m manual --no-skip tests/test_download.py"
        # )
        
        # Test code (runs only if not skipped):
        file_manager = FileManager(temp_dir)
        
        # Ensure credentials are set for the test
        if not test_config.soulseek_username or not test_config.soulseek_password:
             pytest.skip("Soulseek credentials not configured in config.yaml")

        try:
            client = SoulseekClient(test_config, file_manager)
            result = client.download_track(techno_test_track)
            
            if result.success:
                print(f"\n✓ Successfully downloaded: {techno_test_track}")
                print(f"✓ File path: {result.file_path}")
                print(f"✓ Quality: {result.quality}")
                
                # Verify file exists
                assert Path(result.file_path).exists()
            else:
                print(f"\n✗ Download failed: {result.error_message}")
                # Don't fail test - Soulseek availability varies
        
        except RuntimeError as e:
            pytest.skip(f"slsk-batchdl not available: {e}")
    
    def test_download_track_mock(self, techno_test_track, test_config, temp_dir):
        """Test download track with mocked slsk-batchdl."""
        file_manager = FileManager(temp_dir)
        
        with patch('cratesync.soulseek_client.shutil.which', return_value="/usr/bin/slsk-batchdl"):
            with patch('cratesync.soulseek_client.subprocess.run') as mock_run:
                # Mock successful download
                mock_run.return_value = Mock(returncode=0, stdout="Download complete")
                
                client = SoulseekClient(test_config, file_manager)
                
                # The actual download will return None in current implementation
                # This tests the structure is correct
                result = client.download_track(techno_test_track)
                
                assert isinstance(result, DownloadResult)
                assert result.track == techno_test_track
    
    def test_batch_download_with_delay(self, test_config, temp_dir):
        """Test batch download respects rate limiting."""
        file_manager = FileManager(temp_dir)
        
        tracks = [
            Track(title=f"Track {i}", artist="Artist") 
            for i in range(3)
        ]
        
        with patch('cratesync.soulseek_client.shutil.which', return_value="/usr/bin/slsk-batchdl"):
            with patch('cratesync.soulseek_client.time.sleep') as mock_sleep:
                with patch.object(SoulseekClient, 'download_track') as mock_download:
                    # Mock successful downloads
                    mock_download.return_value = DownloadResult(
                        track=tracks[0],
                        success=True,
                        quality="320kbps"
                    )
                    
                    client = SoulseekClient(test_config, file_manager)
                    results = client.download_batch(tracks)
                    
                    # Should call sleep between downloads (not after last one)
                    # So for 3 tracks, sleep is called 2 times
                    assert mock_sleep.call_count == 2
                    assert len(results) == 3


class TestDownloadIntegrationComplete:
    """Complete integration tests for download workflow."""
    
    @pytest.mark.integration
    def test_spotify_to_download_workflow(self, spotify_test_url):
        """
        Test complete workflow: Spotify fetch → Download
        
        This test:
        1. Fetches tracks from Spotify
        2. Prepares them for download
        3. Shows what would be downloaded (without actual download)
        
        Run with: pytest -m integration tests/test_download.py::TestDownloadIntegrationComplete::test_spotify_to_download_workflow
        """
        from cratesync.spotify_fetcher import SpotifyFetcher
        
        try:
            # Fetch playlist
            fetcher = SpotifyFetcher()
            playlist = fetcher.fetch_playlist(spotify_test_url)
            
            assert len(playlist.tracks) > 0
            
            # Prepare tracks for download
            print(f"\n✓ Fetched {len(playlist.tracks)} tracks from Spotify")
            print(f"\nFirst 5 tracks ready for download:")
            
            for i, track in enumerate(playlist.tracks[:5], 1):
                search_query = track.to_search_query()
                filename = track.to_filename()
                
                print(f"{i}. {track}")
                print(f"   Search: {search_query}")
                print(f"   Output: {filename}")
            
            print(f"\n✓ All tracks prepared for download")
            print(f"✓ To complete downloads, configure slsk-batchdl")
        
        except ImportError as e:
            pytest.skip(f"SpotAPI not installed: {e}")


# Run instructions:
#
# Run all download tests:
# pytest tests/test_download.py -v
#
# Run only unit tests (fast, no real downloads):
# pytest -m "not integration and not manual" tests/test_download.py -v
#
# Run integration tests (fetches data but no downloads):
# pytest -m "integration and not manual" tests/test_download.py -v
#
# Run manual tests (ONLY if slsk-batchdl is configured):
# pytest -m manual tests/test_download.py -v

