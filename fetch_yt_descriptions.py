#!/usr/bin/env python3
"""
YouTube Playlist Description Fetcher (Advanced)
Fetches all video descriptions from a YouTube playlist.
Uses multiple methods to work around YouTube restrictions.
"""

import os
import sys
import json
import time
import subprocess
from pathlib import Path

def install_yt_dlp():
    """Install yt-dlp if not already installed."""
    try:
        import yt_dlp
    except ImportError:
        print("Installing yt-dlp...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "yt-dlp"])

def fetch_playlist_with_yt_dlp(playlist_url, output_dir):
    """
    Fetch playlist using yt-dlp command line.
    More reliable than Python API for restricted playlists.
    """
    import yt_dlp
    
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    # Extract just the playlist ID
    if 'list=' in playlist_url:
        playlist_id = playlist_url.split('list=')[1].split('&')[0]
    else:
        print("❌ Invalid playlist URL")
        return 0
    
    playlist_url_clean = f"https://www.youtube.com/playlist?list={playlist_id}"
    
    print(f"Fetching playlist: {playlist_url_clean}")
    print("This may take a moment...\n")
    
    ydl_opts = {
        'quiet': False,
        'no_warnings': False,
        'extract_flat': 'in_playlist',
        'skip_download': True,
        'dump_single_json': False,
        'force_generic_extractor': False,
        'socket_timeout': 60,
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        }
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            print("[*] Extracting playlist info...")
            info = ydl.extract_info(playlist_url_clean, download=False)
            
            if not info or 'entries' not in info:
                print("❌ Failed to extract playlist")
                return 0
            
            entries = [e for e in info.get('entries', []) if e]
            total = len(entries)
            
            if total == 0:
                print("❌ Playlist has 0 videos")
                return 0
            
            print(f"Found {total} videos\n")
            
            successful = 0
            
            for idx, entry in enumerate(entries, 1):
                video_id = entry.get('id')
                title = entry.get('title', 'Unknown')
                
                if not video_id:
                    print(f"[{idx}/{total}] ⚠️  No video ID")
                    continue
                
                try:
                    video_url = f"https://www.youtube.com/watch?v={video_id}"
                    video_opts = {
                        'quiet': True,
                        'skip_download': True,
                        'socket_timeout': 30,
                        'http_headers': ydl_opts['http_headers']
                    }
                    
                    with yt_dlp.YoutubeDL(video_opts) as ydl_video:
                        video_data = ydl_video.extract_info(video_url, download=False)
                        description = video_data.get('description', '')
                        
                        file_path = Path(output_dir) / f"{video_id}.txt"
                        with open(file_path, 'w', encoding='utf-8') as f:
                            f.write(description)
                        
                        print(f"[{idx}/{total}] ✓ {video_id}")
                        successful += 1
                        time.sleep(0.3)
                        
                except Exception as e:
                    print(f"[{idx}/{total}] ✗ {video_id} - {str(e)[:40]}")
            
            print(f"\n{'='*60}")
            print(f"Completed: {successful}/{total} descriptions saved")
            print(f"Output: {os.path.abspath(output_dir)}")
            print(f"{'='*60}")
            
            return successful
    
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return 0

def fetch_with_cli(playlist_url, output_dir):
    """
    Alternative: Use yt-dlp CLI directly via subprocess.
    Sometimes more reliable for restricted content.
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    
    # Extract playlist ID
    if 'list=' in playlist_url:
        playlist_id = playlist_url.split('list=')[1].split('&')[0]
    else:
        print("❌ Invalid playlist URL")
        return 0
    
    playlist_url_clean = f"https://www.youtube.com/playlist?list={playlist_id}"
    
    print(f"Fetching with CLI: {playlist_url_clean}\n")
    
    # Get playlist info as JSON
    try:
        result = subprocess.run([
            sys.executable, '-m', 'yt_dlp',
            '--dump-json',
            '--flat-playlist',
            '-q',
            playlist_url_clean
        ], capture_output=True, text=True, timeout=120)
        
        if result.returncode != 0:
            print(f"CLI Error: {result.stderr}")
            return 0
        
        info = json.loads(result.stdout)
        entries = info.get('entries', [])
        total = len(entries)
        
        if total == 0:
            print("❌ No videos found")
            return 0
        
        print(f"Found {total} videos\n")
        
        successful = 0
        
        for idx, entry in enumerate(entries, 1):
            video_id = entry.get('id')
            
            if not video_id:
                continue
            
            try:
                video_url = f"https://www.youtube.com/watch?v={video_id}"
                
                result = subprocess.run([
                    sys.executable, '-m', 'yt_dlp',
                    '--dump-json',
                    '-q',
                    video_url
                ], capture_output=True, text=True, timeout=60)
                
                if result.returncode == 0:
                    video_data = json.loads(result.stdout)
                    description = video_data.get('description', '')
                    
                    file_path = Path(output_dir) / f"{video_id}.txt"
                    with open(file_path, 'w', encoding='utf-8') as f:
                        f.write(description)
                    
                    print(f"[{idx}/{total}] ✓ {video_id}")
                    successful += 1
                    time.sleep(0.3)
                else:
                    print(f"[{idx}/{total}] ✗ {video_id}")
            
            except Exception as e:
                print(f"[{idx}/{total}] ✗ {video_id} - {str(e)[:40]}")
        
        print(f"\n{'='*60}")
        print(f"Completed: {successful}/{total} saved")
        print(f"Output: {os.path.abspath(output_dir)}")
        print(f"{'='*60}")
        
        return successful
    
    except subprocess.TimeoutExpired:
        print("❌ Request timed out")
        return 0
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fetch_yt_descriptions.py <playlist_url> [output_dir] [--cli]")
        print("\nExamples:")
        print("  python fetch_yt_descriptions.py 'https://www.youtube.com/playlist?list=PLxxxxx'")
        print("  python fetch_yt_descriptions.py 'https://www.youtube.com/playlist?list=PLxxxxx' my_output")
        print("  python fetch_yt_descriptions.py 'https://www.youtube.com/playlist?list=PLxxxxx' my_output --cli")
        sys.exit(1)
    
    # Ensure yt-dlp is installed
    print("[*] Checking yt-dlp installation...")
    install_yt_dlp()
    print("[✓] yt-dlp ready\n")
    
    playlist_url = sys.argv[1]
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "playlist_descriptions"
    use_cli = '--cli' in sys.argv
    
    if use_cli:
        fetch_with_cli(playlist_url, output_dir)
    else:
        fetch_playlist_with_yt_dlp(playlist_url, output_dir)