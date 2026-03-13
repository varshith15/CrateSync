"""Export Beatport playlist to CSV."""

import csv
import sys
from pathlib import Path
from cratesync.beatport_scraper import BeatportScraper

def export_playlist_to_csv(url: str, output_file: str):
    """
    Export Beatport playlist to CSV.
    
    Args:
        url: Beatport playlist URL
        output_file: Path to output CSV file
    """
    print(f"Fetching playlist from: {url}")
    
    # Fetch playlist
    scraper = BeatportScraper()
    playlist = scraper.fetch_playlist(url)
    
    print(f"\n✓ Found {len(playlist.tracks)} tracks in '{playlist.name}'")
    print(f"\nExporting to: {output_file}")
    
    # Export to CSV
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Header
        writer.writerow([
            'Artist',
            'Title',
            'BPM',
            'Key',
            'Album',
            'Remix Info',
            'Source'
        ])
        
        # Data
        for track in playlist.tracks:
            writer.writerow([
                track.artist,
                track.title,
                track.bpm or '',
                track.key or '',
                track.album or '',
                track.remix_info or '',
                track.source
            ])
    
    print(f"✓ Exported {len(playlist.tracks)} tracks to {output_file}")
    print(f"\nPlaylist: {playlist.name}")
    print(f"Source: {playlist.source}")


if __name__ == "__main__":
    # Default values
    playlist_url = "https://www.beatport.com/playlists/share/6418198"
    output_csv = "beatport_playlist_eu_sep_oct_2025.csv"
    
    # Allow command line arguments
    if len(sys.argv) > 1:
        playlist_url = sys.argv[1]
    if len(sys.argv) > 2:
        output_csv = sys.argv[2]
    
    try:
        export_playlist_to_csv(playlist_url, output_csv)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        sys.exit(1)

