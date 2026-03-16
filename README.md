# CrateSync 🎵

**Automated DJ Library Downloader** - Download high-quality tracks (320kbps MP3 or WAV) from Spotify/Beatport playlists via Soulseek, with proper formatting for Rekordbox.

## ✨ Key Features

- 🎯 **No Spotify API Credentials Required!** - Uses SpotAPI to access public playlists
- 🎵 **High-Quality Downloads** - 320kbps MP3 or WAV files suitable for club play
- 📝 **Smart Duplicate Detection** - Never download the same track twice
- 🏷️ **Automatic ID3 Tagging** - Proper metadata for Rekordbox compatibility
- 📊 **Beatport Support** - Extract BPM and key information
- 🎚️ **Quality Validation** - Ensures files meet club-ready standards
- 📁 **Consistent Naming** - "Title - Artist.mp3" format for easy library management

## 🚨 Important Note

**Spotify Developer Portal Status (Jan 2026):** Spotify has temporarily disabled new app registrations. CrateSync solves this by using **SpotAPI**, which accesses public Spotify playlists without requiring API credentials!

### What This Means:
- ✅ No Spotify Developer Account needed
- ✅ No API keys to manage
- ✅ Works with all public Spotify playlists
- ⚠️ Only public playlists (private playlists won't work)

## 📋 Prerequisites

- Python 3.8 or higher
- `slsk-batchdl` (Soulseek downloader)
- Active Soulseek account with shared files (P2P etiquette!)

## 🚀 Installation

### 1. Clone the Repository

```bash
git clone https://github.com/yourusername/cratesync.git
cd cratesync
```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

Or install in development mode:

```bash
pip install -e .
```

### 3. Install slsk-batchdl

```bash
pip install slsk-batchdl
```

### 4. Configure Soulseek

**CRITICAL:** Soulseek is a P2P network. You MUST share files to download successfully.

1. Set up a Soulseek account at [slsknet.org](https://www.slsknet.org/)
2. Configure slsk-batchdl with your credentials
3. Set up a shared folder (users will ban you if you don't share!)

## 📖 Usage

### Download from Spotify Playlist

```bash
cratesync download spotify https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M
```

### Download Single Spotify Track

```bash
cratesync download spotify https://open.spotify.com/track/6rqhFgbbKwnb9MLmUQDhG6
```

### Download from Beatport Playlist

```bash
cratesync download beatport https://www.beatport.com/playlist/my-playlist/123456
```

**Note:** Beatport scraping may be unreliable. If it fails, export your playlist via [Soundiiz](https://soundiiz.com/).

### View Download History

```bash
cratesync history
```

### View Configuration

```bash
cratesync config show
```

### Set Download Directory

```bash
cratesync config set-download-dir /path/to/your/music
```

## ⚙️ Configuration

Edit `config.yaml` to customize settings:

```yaml
download:
  directory: ./downloads
  preferred_quality:
    - "320"  # Try 320kbps MP3 first
    - "wav"  # Fall back to WAV

soulseek:
  timeout: 60
  max_retries: 3
  search_delay: 10  # Seconds between searches (avoid rate limiting)

naming:
  format: "{title} - {artist}"  # Rekordbox-compatible format
  sanitize: true
```

## 🎛️ Quality Standards

CrateSync enforces club-ready quality standards:

| Format | Requirement | Usage |
|--------|-------------|-------|
| **MP3** | 320kbps CBR | Standard club use |
| **WAV** | 16-bit/44.1kHz minimum | Large venues, best quality |
| **Rejected** | <320kbps, YouTube rips | Will not download |

## 📁 File Organization

Downloaded files are automatically:
- Named consistently: `Title - Artist.mp3`
- Tagged with ID3 metadata (title, artist, album, BPM, key)
- Validated for quality (rejects low-bitrate files)
- Organized in your download directory

Perfect for importing into Rekordbox, Serato, or Traktor!

## 🔍 How It Works

```
1. Fetch playlist metadata from Spotify/Beatport
2. Check download history for duplicates
3. Search Soulseek for high-quality files
   - First attempt: 320kbps MP3
   - Fallback: WAV files
4. Validate downloaded file quality
5. Apply ID3 tags with metadata
6. Save to download directory
7. Update history to prevent re-downloads
```

## 🛠️ Project Structure

```
CrateSync/
├── cratesync/              # Core package
│   ├── __init__.py
│   ├── cli.py              # Command-line interface
│   ├── config.py           # Configuration management
│   ├── models.py           # Data models (Track, Playlist)
│   ├── spotify_fetcher.py  # SpotAPI integration (no auth!)
│   ├── beatport_scraper.py # Beatport web scraping
│   ├── soulseek_client.py  # slsk-batchdl wrapper
│   ├── file_manager.py     # File operations & ID3 tagging
│   └── history.py          # Download tracking
├── scripts/                # Standalone utility scripts
│   ├── parse_descriptions.py
│   ├── extract_songs_ocr.py
│   ├── fetch_yt_descriptions.py
│   ├── shorts_generator.py
│   ├── append_playlists_to_csv.py
│   ├── export_playlist_csv.py
│   └── cleanup.py
├── tests/                  # Test suite
│   └── fixtures/           # Test data
├── tools/                  # External binaries (gitignored)
├── output/                 # Generated outputs (gitignored)
│   ├── csv/
│   ├── shorts/
│   ├── descriptions/
│   └── cache/
├── downloads/              # Downloaded music (gitignored)
├── config.yaml             # User configuration
├── requirements.txt        # Python dependencies
└── README.md               # This file
```

## ⚠️ Important Warnings

### Soulseek Etiquette

1. **Share to Download:** Configure a shared folder or users will ban you
2. **Rate Limiting:** CrateSync adds 10-second delays between searches
3. **Queue Limits:** Don't download 500 tracks at once

### Legal Considerations

- This tool is for **personal use only**
- Respect copyright laws in your jurisdiction
- Support artists by purchasing tracks when possible
- Soulseek is a P2P network - understand the implications

### Beatport Scraping

- Beatport has no public API
- Web scraping may break if they change their HTML
- Consider using Soundiiz to export playlists as CSV if scraping fails

## 🐛 Troubleshooting

### "SpotAPI is not installed"

```bash
pip install spotapi
```

### "slsk-batchdl is not installed"

```bash
pip install slsk-batchdl
```

### "Could not fetch playlist"

- Ensure the playlist is **public** (SpotAPI only works with public playlists)
- Check your internet connection
- Try the URL in a browser to verify it's accessible

### "No results found on Soulseek"

- Check that slsk-batchdl is configured correctly
- Ensure you're sharing files (P2P requirement)
- Try a different search query or quality setting
- The track may not be available on Soulseek

### Beatport Scraping Fails

1. Export your playlist via [Soundiiz](https://soundiiz.com/)
2. Convert to CSV format
3. Manually process the CSV

## 🔮 Future Enhancements

- [ ] Complete slsk-batchdl integration (currently simplified)
- [ ] Spectrogram analysis to detect fake 320kbps files
- [ ] Extended Mix detection and preference
- [ ] Playlist sync mode (watch for new tracks)
- [ ] Integration with DJ software APIs
- [ ] Support for more streaming platforms

## 📝 Development Notes

### slsk-batchdl Integration

The current implementation provides a **simplified** slsk-batchdl wrapper. For production use, you would need to:

1. Study slsk-batchdl's actual CLI interface
2. Parse its output to detect success/failure
3. Implement file discovery after download
4. Add comprehensive error handling
5. Handle edge cases (timeouts, no results, etc.)

The structure is in place - just needs completion based on actual slsk-batchdl behavior.

## 🤝 Contributing

Contributions welcome! Areas that need work:

- Complete slsk-batchdl integration
- Improve Beatport scraping reliability
- Add tests
- Improve error handling
- Add more streaming platforms

## 📄 License

MIT License - See LICENSE file for details

## 🙏 Acknowledgments

- **SpotAPI** - For making Spotify access possible without credentials
- **slsk-batchdl** - For Soulseek integration
- **Mutagen** - For audio file tagging
- The DJ community for inspiration

## 📞 Support

- Open an issue on GitHub
- Check existing issues for solutions
- Read the troubleshooting section above

---

**Made with ❤️ for DJs who want to automate their library management**

*Remember: Support artists by purchasing tracks when possible. This tool is for personal library management only.*

