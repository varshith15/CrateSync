"""Append multiple Beatport playlists to a CSV file with artist and title only."""

import csv
import sys
from pathlib import Path
from cratesync.beatport_scraper import BeatportScraper

def get_combined_title(track):
    """
    Combine title with remix info for better sldl matching.
    
    Args:
        track: Track object
        
    Returns:
        Combined title string
    """
    title = track.title
    
    # If remix info exists and is not already in title, append it
    if track.remix_info:
        remix_lower = track.remix_info.lower()
        title_lower = title.lower()
        
        # Check if remix info is already in the title
        if remix_lower not in title_lower:
            title = f"{title} {track.remix_info}"
    
    return title.strip()


def append_playlists_to_csv(playlist_urls: list, csv_file: str):
    """
    Fetch multiple playlists and append to CSV.
    
    Args:
        playlist_urls: List of Beatport playlist URLs
        csv_file: Path to CSV file (will be created or appended to)
    """
    scraper = BeatportScraper()
    all_tracks = []
    existing_tracks = set()
    
    # Read existing tracks to avoid duplicates
    csv_path = Path(csv_file)
    if csv_path.exists():
        print(f"Reading existing tracks from: {csv_file}")
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Create a unique key for deduplication
                key = (row['artist'].strip().lower(), row['title'].strip().lower())
                existing_tracks.add(key)
        print(f"✓ Found {len(existing_tracks)} existing tracks\n")
    
    # Fetch all playlists
    for i, url in enumerate(playlist_urls, 1):
        print(f"\n{'='*60}")
        print(f"Playlist {i}/{len(playlist_urls)}")
        print(f"{'='*60}")
        
        try:
            playlist = scraper.fetch_playlist(url)
            print(f"✓ Fetched '{playlist.name}' with {len(playlist.tracks)} tracks")
            
            # Add tracks with deduplication
            new_tracks = 0
            for track in playlist.tracks:
                combined_title = get_combined_title(track)
                key = (track.artist.strip().lower(), combined_title.strip().lower())
                
                if key not in existing_tracks:
                    all_tracks.append({
                        'artist': track.artist,
                        'title': combined_title
                    })
                    existing_tracks.add(key)
                    new_tracks += 1
            
            print(f"✓ Added {new_tracks} new tracks ({len(playlist.tracks) - new_tracks} duplicates skipped)")
            
        except Exception as e:
            print(f"✗ Error fetching playlist: {e}")
            continue
    
    if not all_tracks:
        print(f"\n✓ No new tracks to add (all tracks already exist in CSV)")
        return
    
    # Append to CSV
    print(f"\n{'='*60}")
    print(f"Writing to CSV: {csv_file}")
    print(f"{'='*60}")
    
    mode = 'a' if csv_path.exists() else 'w'
    write_header = not csv_path.exists()
    
    with open(csv_file, mode, newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['artist', 'title'])
        
        if write_header:
            writer.writeheader()
        
        writer.writerows(all_tracks)
    
    print(f"✓ Appended {len(all_tracks)} new tracks to {csv_file}")
    
    # Show final count
    total_count = len(existing_tracks)
    print(f"\nTotal tracks in CSV: {total_count}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python append_playlists_to_csv.py <csv_file> <playlist_url1> [playlist_url2] ...")
        print("\nExample:")
        print('  python scripts/append_playlists_to_csv.py output/csv/eu_techno.csv "https://www.beatport.com/playlists/share/123" "https://www.beatport.com/playlists/share/456"')
        sys.exit(1)
    
    csv_file = sys.argv[1]
    playlist_urls = sys.argv[2:]
    
    if not playlist_urls:
        print("Error: Please provide at least one playlist URL")
        sys.exit(1)
    
    print(f"CSV File: {csv_file}")
    print(f"Playlists to fetch: {len(playlist_urls)}")
    
    try:
        append_playlists_to_csv(playlist_urls, csv_file)
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

