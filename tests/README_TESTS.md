# CrateSync Test Suite

Comprehensive tests for all CrateSync components.

## 🚀 Quick Start

### Install Test Dependencies

```bash
pip install -r requirements.txt
```

This includes pytest and related testing tools.

### Run All Tests

```bash
# Run all unit tests (fast, no external calls)
pytest -m "not integration and not manual"

# Run everything including integration tests
pytest

# Run with coverage
pytest --cov=cratesync --cov-report=html
```

## 📁 Test Structure

```
tests/
├── __init__.py
├── conftest.py              # Shared fixtures and configuration
├── test_models.py           # Data model tests
├── test_spotify_fetcher.py  # Spotify integration tests
├── test_beatport_scraper.py # Beatport scraping tests
├── test_download.py         # Download workflow tests
└── README_TESTS.md          # This file
```

## 🎯 Test Categories

### Unit Tests (Fast)

Pure unit tests with no external dependencies:

```bash
pytest -m "not integration and not manual" -v
```

These tests:
- ✅ Run instantly
- ✅ No network calls
- ✅ Use mocks/fixtures
- ✅ Safe to run anytime

### Integration Tests

Tests that make real API calls or web requests:

```bash
pytest -m integration -v
```

These tests:
- ⚠️ Make real HTTP requests
- ⚠️ Require internet connection
- ⚠️ May be slow
- ⚠️ May fail if services are down

### Manual Tests

Tests requiring manual setup:

```bash
pytest -m manual -v
```

These tests:
- ⚠️ Require slsk-batchdl installation
- ⚠️ Require Soulseek configuration
- ⚠️ May make actual downloads
- ⚠️ Should be run manually only

## 🧪 Running Individual Components

### Test Spotify Fetcher

```bash
# Unit tests only
pytest tests/test_spotify_fetcher.py -m "not integration" -v

# Integration test with REAL Spotify playlist
pytest tests/test_spotify_fetcher.py::TestSpotifyFetcherIntegration::test_fetch_real_playlist -v
```

**Test URL:** https://open.spotify.com/playlist/5ipQ1JZVePnGi1So7stpEE

### Test Beatport Scraper

```bash
# Unit tests only
pytest tests/test_beatport_scraper.py -m "not integration" -v

# Integration test with REAL Beatport playlist
pytest tests/test_beatport_scraper.py::TestBeatportScraperIntegration::test_fetch_real_beatport_playlist -v
```

**Test URL:** https://www.beatport.com/playlists/share/6358689

**Note:** Beatport scraping may fail if they change their HTML. If it fails, use Soundiiz.

### Test Download Workflow

```bash
# Unit tests only (mocked)
pytest tests/test_download.py -m "not integration and not manual" -v

# Integration test (Spotify → Download prep)
pytest tests/test_download.py::TestDownloadIntegrationComplete::test_spotify_to_download_workflow -v

# Manual test (REAL download - requires slsk-batchdl)
pytest tests/test_download.py -m manual -v
```

**Test Track:** Amelie Lens - Bells & Whistles (well-known techno track)

## 📊 Test Results

### Expected Output

**✅ Unit Tests:**
```
tests/test_models.py ..................... [ 45%]
tests/test_spotify_fetcher.py ....        [ 60%]
tests/test_beatport_scraper.py ...        [ 75%]
tests/test_download.py ........           [100%]

=================== 30 passed in 2.45s ===================
```

**✅ Integration Tests:**
```
tests/test_spotify_fetcher.py::...::test_fetch_real_playlist

✓ Successfully fetched playlist: [Playlist Name]
✓ Found 25 tracks

First 3 tracks:
1. Artist - Track Title
   Album: Album Name
   Duration: 5:32

PASSED [100%]
```

## 🔧 Test Configuration

### Pytest Markers

Defined in `pytest.ini`:

- `@pytest.mark.integration` - Real API/web calls
- `@pytest.mark.manual` - Requires manual setup
- `@pytest.mark.slow` - Takes significant time
- `@pytest.mark.unit` - Fast unit tests (default)

### Shared Fixtures

Defined in `conftest.py`:

- `temp_dir` - Temporary directory for tests
- `test_config` - Test configuration
- `sample_track` - Sample techno track
- `techno_test_track` - Amelie Lens track
- `spotify_test_url` - Your Spotify test playlist
- `beatport_test_url` - Your Beatport test playlist

## 🎨 Example Test Runs

### 1. Quick Smoke Test

```bash
# Run only unit tests - should complete in seconds
pytest -m "not integration and not manual" --tb=line
```

### 2. Test Spotify Integration

```bash
# Test with your actual Spotify playlist
pytest tests/test_spotify_fetcher.py::TestSpotifyFetcherIntegration::test_fetch_real_playlist -s
```

The `-s` flag shows print statements so you can see the tracks found.

### 3. Test Complete Workflow

```bash
# Spotify fetch → Download prep (no actual download)
pytest tests/test_download.py::TestDownloadIntegrationComplete::test_spotify_to_download_workflow -s
```

### 4. Test Data Models

```bash
# Test all data model functionality
pytest tests/test_models.py -v
```

## ⚠️ About slsk-batchdl

**Important:** `slsk-batchdl` is NOT available via pip!

The package you tried to install doesn't exist in PyPI. Options:

1. **Find alternative:** Look for `soulseek-python` or similar packages
2. **Manual install:** Check GitHub for slsk-batchdl repository
3. **Skip download tests:** Run only unit and integration tests (Spotify/Beatport)

Currently, download tests are **mocked** or **skipped** to allow testing without slsk-batchdl.

## 📈 Coverage Report

Generate coverage report:

```bash
pytest --cov=cratesync --cov-report=html --cov-report=term

# Open coverage report
open htmlcov/index.html
```

## 🐛 Debugging Tests

### Run Single Test

```bash
pytest tests/test_models.py::TestTrack::test_to_filename -v
```

### Show Print Statements

```bash
pytest tests/test_spotify_fetcher.py -s
```

### Drop into Debugger on Failure

```bash
pytest --pdb
```

### Show Full Traceback

```bash
pytest --tb=long
```

## ✨ CI/CD Integration

For continuous integration:

```yaml
# .github/workflows/test.yml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-python@v2
        with:
          python-version: '3.10'
      - run: pip install -r requirements.txt
      - run: pytest -m "not integration and not manual"
```

## 📝 Writing New Tests

### Template for New Test

```python
import pytest
from cratesync.models import Track

class TestMyFeature:
    """Test MyFeature class."""
    
    def test_basic_functionality(self):
        """Test basic functionality."""
        # Arrange
        track = Track(title="Test", artist="Artist")
        
        # Act
        result = track.to_filename()
        
        # Assert
        assert result == "Test - Artist.mp3"
    
    @pytest.mark.integration
    def test_with_real_data(self):
        """Test with real data."""
        # This test makes real API calls
        pass
```

### Best Practices

1. ✅ Use descriptive test names
2. ✅ One assertion per test when possible
3. ✅ Use fixtures for common setup
4. ✅ Mark integration/manual tests appropriately
5. ✅ Add docstrings explaining what's tested
6. ✅ Mock external dependencies in unit tests

## 🎉 Summary

- **Fast Unit Tests:** `pytest -m "not integration and not manual"`
- **Spotify Test:** `pytest tests/test_spotify_fetcher.py -m integration`
- **Beatport Test:** `pytest tests/test_beatport_scraper.py -m integration`
- **Download Test:** `pytest tests/test_download.py` (mocked, safe)
- **All Tests:** `pytest` (includes integration tests)

---

**Note:** slsk-batchdl integration is mocked/skipped. To complete it, you'll need to find and install the actual Soulseek download tool.

