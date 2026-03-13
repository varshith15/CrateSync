#!/bin/bash
# Test runner script for CrateSync

set -e

echo "=========================================="
echo "CrateSync Test Suite"
echo "=========================================="
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Function to run tests
run_tests() {
    local test_name=$1
    local test_command=$2
    
    echo -e "${YELLOW}Running: $test_name${NC}"
    echo "Command: $test_command"
    echo ""
    
    if eval $test_command; then
        echo -e "${GREEN}✓ $test_name PASSED${NC}"
    else
        echo -e "${RED}✗ $test_name FAILED${NC}"
        return 1
    fi
    echo ""
}

# Main menu
echo "Select test suite to run:"
echo ""
echo "1) Unit Tests (fast, no external calls)"
echo "2) All Tests (including integration)"
echo "3) Spotify Integration Test"
echo "4) Beatport Integration Test"
echo "5) Download Workflow Test"
echo "6) Data Models Test"
echo "7) Run All with Coverage"
echo "8) Custom pytest command"
echo ""

read -p "Enter choice [1-8]: " choice

case $choice in
    1)
        run_tests "Unit Tests" "pytest -m 'not integration and not manual' -v"
        ;;
    2)
        run_tests "All Tests" "pytest -v"
        ;;
    3)
        echo "Testing with URL: https://open.spotify.com/playlist/5ipQ1JZVePnGi1So7stpEE"
        run_tests "Spotify Integration" "pytest tests/test_spotify_fetcher.py::TestSpotifyFetcherIntegration::test_fetch_real_playlist -s -v"
        ;;
    4)
        echo "Testing with URL: https://www.beatport.com/playlists/share/6358689"
        run_tests "Beatport Integration" "pytest tests/test_beatport_scraper.py::TestBeatportScraperIntegration::test_fetch_real_beatport_playlist -s -v"
        ;;
    5)
        run_tests "Download Workflow" "pytest tests/test_download.py -m 'not manual' -v"
        ;;
    6)
        run_tests "Data Models" "pytest tests/test_models.py -v"
        ;;
    7)
        run_tests "Coverage Report" "pytest --cov=cratesync --cov-report=html --cov-report=term-missing"
        echo ""
        echo -e "${GREEN}Coverage report generated at: htmlcov/index.html${NC}"
        echo "Open with: open htmlcov/index.html (macOS) or xdg-open htmlcov/index.html (Linux)"
        ;;
    8)
        read -p "Enter pytest command: " custom_cmd
        run_tests "Custom Command" "$custom_cmd"
        ;;
    *)
        echo -e "${RED}Invalid choice${NC}"
        exit 1
        ;;
esac

echo ""
echo "=========================================="
echo "Test run complete!"
echo "=========================================="

