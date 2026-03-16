#!/usr/bin/env python3
"""
Parse YouTube DJ Set Descriptions with Groq Free API
Extracts artist and title from tracklists and creates a CSV file.
Uses gpt-oss-20b for highest quality JSON extraction.
Features: Rate limit handling, resumable progress, live CSV updates.
"""

import os
import sys
import csv
import glob
import json
import time
from pathlib import Path

if not os.getenv("GROQ_API_KEY"):
    raise RuntimeError(
        "Missing GROQ_API_KEY. Set it in your shell environment (or a local .env) before running."
    )

def install_groq():
    """Install groq if not already installed."""
    try:
        import groq
    except ImportError:
        print("Installing groq...")
        os.system(f"{sys.executable} -m pip install groq")

def read_descriptions(input_dir):
    """Read all .txt files from the input directory."""
    descriptions = {}
    txt_files = sorted(glob.glob(os.path.join(input_dir, "*.txt")))
    
    if not txt_files:
        print(f"❌ No .txt files found in {input_dir}")
        return descriptions
    
    print(f"[*] Found {len(txt_files)} description files\n")
    
    for txt_file in txt_files:
        video_id = Path(txt_file).stem
        with open(txt_file, 'r', encoding='utf-8') as f:
            content = f.read()
            descriptions[video_id] = content
    
    return descriptions

def load_progress_cache(cache_file):
    """Load the list of already processed video IDs."""
    if os.path.exists(cache_file):
        with open(cache_file, 'r') as f:
            return set(line.strip() for line in f if line.strip())
    return set()

def save_progress_cache(cache_file, processed_ids):
    """Save the list of processed video IDs."""
    with open(cache_file, 'w') as f:
        for video_id in sorted(processed_ids):
            f.write(f"{video_id}\n")

def extract_tracklist_with_groq(descriptions, output_file, cache_file):
    """
    Use Groq to extract artist/title pairs from descriptions.
    Handles: missing tracklists, various formats, timestamps, rankings.
    Uses gpt-oss-20b for best quality, falls back to other models.
    """
    from groq import Groq
    
    client = Groq()  # Uses GROQ_API_KEY environment variable
    
    # Load already processed videos
    processed = load_progress_cache(cache_file)
    total_descriptions = len(descriptions)
    remaining = total_descriptions - len(processed)
    
    if processed:
        print(f"[*] Resuming from checkpoint: {len(processed)}/{total_descriptions} already processed\n")
    
    all_tracks = []
    current_idx = 0
    max_retries = 3
    
    # List of models to try (in order of preference)
    # gpt-oss-20b: 20B params, best quality for JSON extraction (8K TPM, 30 RPM)
    # mixtral-8x7b: fast but sometimes less reliable (70K TPM, 30 RPM)
    # llama-3.1-8b: lightweight fallback (6K TPM, 30 RPM)
    models = [
        "moonshotai/kimi-k2-instruct",
    ]
    
    for video_id, description in descriptions.items():
        current_idx += 1
        
        # Skip already processed videos
        if video_id in processed:
            continue
        
        print(f"[{current_idx}/{total_descriptions}] Processing {video_id}...", end=" ")
        sys.stdout.flush()
        
        prompt = """You are a DJ set analyst. Extract the tracklist from this description.

CRITICAL RULES:
1. Return ONLY a JSON array of objects with "artist" and "title" fields
2. NO markdown, NO explanations, NO additional text
3. If there's NO tracklist or EMPTY tracklist, return: []
4. Extract artist and title ONLY - remove timestamps, rankings, (Original Mix), remix info
5. Handle these formats:
   - "Artist - Title"
   - "Number. Artist - Title"
   - "[timestamp] Number. Artist - Title"
   - "Artist feat. Someone - Title" (keep feat. info in artist)
6. Normalize whitespace
7. Keep parenthetical info only if it's part of the actual title

EXAMPLE:
Input: "[00:01:49] 2. Keith Carnal - Cynicism (Original Mix)"
Output: {"artist": "Keith Carnal", "title": "Cynicism"}

Input: "5. MIKROTAKT feat. Åre:gone - Stimulance (Åre.gone Remix)"
Output: {"artist": "MIKROTAKT feat. Åre:gone", "title": "Stimulance"}

Return ONLY the JSON array, nothing else:

Description:
""" + description

        retry_count = 0
        success = False
        model_idx = 0
        
        while retry_count < max_retries and not success and model_idx < len(models):
            try:
                model = models[model_idx]
                message = client.chat.completions.create(
                    model=model,
                    max_tokens=2000,
                    temperature=0.1,  # Lower temperature for consistent JSON
                    messages=[
                        {"role": "user", "content": prompt}
                    ]
                )
                
                response_text = message.choices[0].message.content.strip()
                
                # Parse JSON response
                try:
                    tracks = json.loads(response_text)
                    if isinstance(tracks, list):
                        all_tracks.extend(tracks)
                        print(f"✓ {len(tracks)} tracks")
                        success = True
                    else:
                        print(f"⚠️  Invalid response format")
                        success = True
                except json.JSONDecodeError:
                    print(f"⚠️  JSON parse error")
                    success = True
            
            except Exception as e:
                error_str = str(e).lower()
                
                # Model not available, try next one
                if 'model' in error_str and 'not found' in error_str:
                    model_idx += 1
                    if model_idx < len(models):
                        continue
                    else:
                        print(f"✗ No models available")
                        success = True
                
                # Rate limit error detection
                elif 'rate_limit' in error_str or '429' in error_str or 'overloaded' in error_str or 'quota' in error_str:
                    retry_count += 1
                    if retry_count < max_retries:
                        wait_time = 10 + (retry_count * 10)  # 10s, 20s, 30s backoff
                        print(f"⏸️  Rate limit hit, waiting {wait_time}s (retry {retry_count}/{max_retries})")
                        time.sleep(wait_time)
                    else:
                        print(f"✗ Rate limit exceeded after {max_retries} retries, skipping")
                        success = True
                else:
                    # Print error for debugging
                    error_msg = str(e)
                    if len(error_msg) > 80:
                        error_msg = error_msg[:80] + "..."
                    print(f"✗ Error: {error_msg}")
                    success = True
        
        # Mark as processed and save progress
        processed.add(video_id)
        save_progress_cache(cache_file, processed)
        
        # Update CSV after every successful extraction
        if all_tracks:
            deduped_tracks, _ = deduplicate_tracks(all_tracks)
            save_to_csv(deduped_tracks, output_file, silent=True)
        
        # Respectful rate limiting: 2 sec between requests for 30 RPM limit
        # 30 requests per minute = 1 request every 2 seconds max
        time.sleep(2)
    
    return all_tracks

def deduplicate_tracks(tracks):
    """
    Remove duplicate tracks while preserving order.
    Uses (artist, title) as the key for deduplication.
    Case-insensitive comparison.
    """
    seen = set()
    deduped = []
    duplicates = 0
    
    for track in tracks:
        # Validate track structure
        if not isinstance(track, dict):
            continue
        
        artist = track.get('artist', '').strip()
        title = track.get('title', '').strip()
        
        # Skip empty tracks
        if not artist or not title:
            continue
        
        # Create a key for deduplication (case-insensitive)
        key = (artist.lower(), title.lower())
        
        if key not in seen:
            seen.add(key)
            deduped.append(track)
        else:
            duplicates += 1
    
    return deduped, duplicates

def save_to_csv(tracks, output_file, silent=False):
    """Save extracted tracks to CSV file."""
    if not tracks:
        if not silent:
            print("❌ No tracks to save")
        return False
    
    try:
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['artist', 'title'])
            writer.writeheader()
            writer.writerows(tracks)
        
        if not silent:
            print(f"✓ Saved {len(tracks)} unique tracks to {output_file}")
        return True
    
    except Exception as e:
        if not silent:
            print(f"❌ Error saving CSV: {str(e)}")
        return False

def main():
    if len(sys.argv) < 2:
        print("Usage: python parse_groq.py <input_dir> [output_file]")
        print("\nExample:")
        print("  python scripts/parse_descriptions.py ./output/descriptions")
        print("  python scripts/parse_descriptions.py ./output/descriptions output/csv/tracks.csv")
        print("\nFeatures:")
        print("  • Uses gpt-oss-20b for best quality")
        print("  • Resumable progress (saved to .progress)")
        print("  • Rate limit handling with exponential backoff")
        print("  • Live CSV updates after each track")
        print("  • Can interrupt with Ctrl+C and resume later")
        sys.exit(1)
    
    input_dir = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else "output/csv/tracks.csv"
    cache_file = f"{output_file}.progress"
    
    if not os.path.isdir(input_dir):
        print(f"❌ Directory not found: {input_dir}")
        sys.exit(1)
    
    # Check for API key
    if not os.environ.get('GROQ_API_KEY'):
        print("❌ GROQ_API_KEY environment variable not set")
        print("\n   Get a free API key from: https://console.groq.com")
        print("   Then set it with: export GROQ_API_KEY='your-api-key'")
        sys.exit(1)
    
    # Install Groq if needed
    print("[*] Checking dependencies...")
    install_groq()
    
    print(f"\n[*] Reading descriptions from: {input_dir}")
    descriptions = read_descriptions(input_dir)
    
    if not descriptions:
        sys.exit(1)
    
    processed = load_progress_cache(cache_file)
    remaining = len(descriptions) - len(processed)
    
    print(f"\n[*] Processing with Groq API")
    print(f"    Primary model: gpt-oss-20b (20B params, best for JSON)")
    print(f"    Fallback: mixtral-8x7b-32768, llama-3.1-8b-instant")
    print(f"    Rate limit: 2 sec between requests (30 RPM)")
    if remaining > 0:
        print(f"    Estimated time: ~{remaining * 2 // 60} minutes ({remaining} remaining)\n")
    else:
        print(f"    All descriptions already processed!\n")
    
    tracks = extract_tracklist_with_groq(descriptions, output_file, cache_file)
    
    print(f"\n[*] Deduplicating tracks...")
    deduped_tracks, duplicates = deduplicate_tracks(tracks)
    
    print(f"\n{'='*70}")
    print(f"FINAL RESULTS")
    print(f"{'='*70}")
    print(f"Total descriptions processed:    {len(descriptions)}")
    print(f"Total tracks extracted:          {len(tracks)}")
    print(f"Duplicate tracks removed:        {duplicates}")
    print(f"Final unique tracks in CSV:      {len(deduped_tracks)}")
    print(f"CSV file:                        {os.path.abspath(output_file)}")
    print(f"Progress cache:                  {os.path.abspath(cache_file)}")
    print(f"{'='*70}")
    
    if save_to_csv(deduped_tracks, output_file):
        print(f"\n[✓] CSV saved: {os.path.abspath(output_file)}")
        
        # Show first few rows
        print(f"\nFirst 10 tracks in your CSV:")
        for i, track in enumerate(deduped_tracks[:10], 1):
            print(f"  {i:2d}. {track['artist']:30s} - {track['title']}")
        
        if len(deduped_tracks) > 10:
            print(f"  ... and {len(deduped_tracks) - 10} more")
        
        print(f"\n[✓] Progress cache saved to: {cache_file}")
        print(f"    You can resume at any time by running the same command again")
    else:
        sys.exit(1)

if __name__ == "__main__":
    main()