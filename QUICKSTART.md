# CrateSync - Quick Start Guide

Get up and running in 5 minutes! 🚀

## Step 1: Install Dependencies

```bash
# Install Python packages
pip install -r requirements.txt

# Install slsk-batchdl (Soulseek downloader)
pip install slsk-batchdl
```

## Step 2: Install CrateSync

```bash
# Install in development mode
pip install -e .
```

## Step 3: Test the Installation

```bash
# Check if cratesync is installed
cratesync --version

# View configuration
cratesync config show
```

## Step 4: Try Downloading a Playlist

### Example: Spotify Playlist

```bash
cratesync download spotify https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M
```

**Note:** The current version will fetch and display track metadata. Full slsk-batchdl integration needs to be completed for actual downloads.

### What You'll See:

1. ✅ Playlist fetched from Spotify (no auth needed!)
2. ✅ Track metadata extracted (artist, title, album, duration)
3. ✅ Duplicate detection (checks if already downloaded)
4. ✅ Search queries optimized for Soulseek
5. ✅ Output filenames formatted for Rekordbox

## Step 5: Configure Your Settings

Edit `config.yaml`:

```yaml
download:
  directory: ./downloads  # Change to your music folder
  preferred_quality:
    - "320"  # Try 320kbps MP3 first
    - "wav"  # Fall back to WAV

soulseek:
  timeout: 60
  max_retries: 3
  search_delay: 10

naming:
  format: "{title} - {artist}"
```

Or use the CLI:

```bash
cratesync config set-download-dir /path/to/your/music
```

## 🎯 What Works Right Now

✅ **Fully Implemented:**
- Spotify playlist/track fetching (no API credentials!)
- Beatport playlist scraping
- Track metadata extraction
- Duplicate detection
- Download history tracking
- File naming and sanitization
- ID3 tag structure
- Configuration management
- CLI interface with colored output

⚠️ **Needs Completion:**
- slsk-batchdl integration (structure in place, needs actual implementation)
- File quality validation (after download)
- Automatic ID3 tag writing (after download)

## 📝 Example Workflow

### 1. Fetch a Spotify Playlist

```bash
cratesync download spotify https://open.spotify.com/playlist/YOUR_PLAYLIST_ID
```

**Output:**
```
============================================================
CrateSync - Spotify Downloader
============================================================

Initializing...
SpotifyFetcher(using SpotAPI - no auth required)

Fetching Spotify playlist...
Successfully fetched playlist 'My DJ Mix' with 25 tracks

✓ Found 25 tracks in 'My DJ Mix'

Checking for already downloaded tracks...

Tracks to download: 25

Tracks ready for download:

1. Artist Name - Track Title
   Album: Album Name
   Duration: 5:32
   Search query: Artist Name Track Title
   Output filename: Track Title - Artist Name.mp3

...
```

### 2. View Download History

```bash
cratesync history
```

### 3. Check Configuration

```bash
cratesync config show
```

## 🔧 Next Steps for Full Functionality

To complete the slsk-batchdl integration:

1. **Study slsk-batchdl documentation:**
   ```bash
   slsk-batchdl --help
   ```

2. **Test manual downloads:**
   ```bash
   slsk-batchdl --artist "Artist Name" --title "Track Title" --output ./downloads
   ```

3. **Update `cratesync/soulseek_client.py`:**
   - Parse slsk-batchdl output
   - Detect downloaded files
   - Handle errors properly

4. **Test the integration:**
   ```bash
   cratesync download spotify YOUR_PLAYLIST_URL
   ```

## 🎵 Recommended Test Playlists

Try these public Spotify playlists:

- **Electronic:** `https://open.spotify.com/playlist/37i9dQZF1DX4dyzvuaRJ0n`
- **House:** `https://open.spotify.com/playlist/37i9dQZF1DX70RN3TfWWJh`
- **Techno:** `https://open.spotify.com/playlist/37i9dQZF1DX6J5NfMJS675`

## 💡 Tips

1. **Start Small:** Test with a small playlist (5-10 tracks) first
2. **Check Duplicates:** Run the same playlist twice to test duplicate detection
3. **Monitor Output:** Watch the colored output for errors or warnings
4. **Share Files:** Remember to configure Soulseek sharing (P2P requirement)

## 🐛 Common Issues

### "SpotAPI is not installed"
```bash
pip install spotapi
```

### "slsk-batchdl is not installed"
```bash
pip install slsk-batchdl
```

### "Could not fetch playlist"
- Make sure the playlist is **public**
- Check the URL is correct
- Try opening it in a browser first

## 📚 More Information

- Full documentation: See `README.md`
- Configuration details: See `config.yaml`
- Project structure: See `README.md` → Project Structure

---

**Happy DJing! 🎧**

