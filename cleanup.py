import os
import argparse
import pandas as pd
import numpy as np
import librosa
from pydub import AudioSegment
from tqdm import tqdm
import shutil
import warnings
import sys

# ================= CONFIGURATION =================
INDEX_FILENAME = '_index.csv'

# CUTOFF CONFIGURATION
CHECK_FREQ_LOW = 15000  # "Safe" band (High Mids)
CHECK_FREQ_HIGH = 17000 # "Suspect" band (Highs)

# If the High band is this much quieter than the Low band, it's suspicious.
CLIFF_THRESHOLD_DB = 24 

# Absolute minimum energy to count as "signal"
SILENCE_THRESHOLD_DB = -80
# =================================================

# Suppress librosa warnings
warnings.filterwarnings('ignore')

def get_args():
    parser = argparse.ArgumentParser(description="Process music collection for DJing.")
    
    parser.add_argument('--dir', type=str, default=".", 
                        help="Path to the directory containing _index.csv and music files.")

    parser.add_argument('--dry-run', action='store_true', 
                        help="Scan all files, print report, NO changes made.")

    parser.add_argument('--delete-originals', action='store_true', 
                        help="Delete original FLAC/WAV after conversion.")
    
    parser.add_argument('--keep-bad', action='store_true', 
                        help="If set, bad quality MP3s are NOT deleted. They are marked in the CSV and left as-is.")
    
    parser.add_argument('--bitrate', type=str, default="320k", 
                        help="Target bitrate for conversion (Default: 320k).")

    return parser.parse_args()

def clean_filename(text):
    if not isinstance(text, str) or pd.isna(text): return "Unknown"
    keep = (" ", ".", "_", "-", "(", ")", "[", "]")
    cleaned = "".join(c for c in text if c.isalnum() or c in keep).strip()
    return cleaned

def check_audio_quality(filepath):
    """
    V2: Cliff Detection Algorithm.
    Compares energy in the 15kHz band vs the 17kHz band.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            
            # 1. Load Audio (Native Rate is CRITICAL)
            duration = librosa.get_duration(path=filepath)
            if duration < 30: 
                return True, "Short File (Skipped)"
            
            # Load 30s from the middle
            offset = duration / 2
            y, sr = librosa.load(filepath, sr=None, offset=offset, duration=30, mono=True)
            
            # 2. Compute STFT (Spectrogram)
            S = np.abs(librosa.stft(y, n_fft=2048))
            S_db = librosa.amplitude_to_db(S, ref=np.max)
            
            # 3. Frequency Bin Mapping
            fft_freqs = librosa.fft_frequencies(sr=sr)
            
            bin_low_start = np.argmax(fft_freqs > 14000)
            bin_low_end = np.argmax(fft_freqs > 15000)
            bin_high_start = np.argmax(fft_freqs > 17000)
            bin_high_end = np.argmax(fft_freqs > 18000)
            
            if bin_high_end <= bin_high_start:
                 return False, f"Low Sample Rate ({sr}Hz)"

            # 4. Measure Energy
            band_low_energy = np.mean(np.percentile(S_db[bin_low_start:bin_low_end, :], 95, axis=1))
            band_high_energy = np.mean(np.percentile(S_db[bin_high_start:bin_high_end, :], 95, axis=1))
            
            # 5. The "Cliff" Check
            db_drop = band_low_energy - band_high_energy
            has_high_content = band_high_energy > SILENCE_THRESHOLD_DB
            is_brickwall = db_drop > CLIFF_THRESHOLD_DB
            
            debug_msg = f"15k: {band_low_energy:.1f}dB | 17k: {band_high_energy:.1f}dB | Drop: {db_drop:.1f}dB"
            
            if not has_high_content:
                if band_low_energy > -60:
                    return False, f"Hard Cutoff (Silent >17k) [{debug_msg}]"
                else:
                    return True, f"Dark/Quiet Track (Natural) [{debug_msg}]"
            
            if has_high_content and is_brickwall:
                return False, f"Transcode Cliff Detected (> {CLIFF_THRESHOLD_DB}dB drop) [{debug_msg}]"
                
            return True, f"Good Extension (Drop {db_drop:.1f}dB) [{debug_msg}]"

    except Exception as e:
        return False, f"Read Error: {str(e)}"

def process_music_collection():
    args = get_args()
    music_dir = os.path.abspath(args.dir)
    index_path = os.path.join(music_dir, INDEX_FILENAME)
    
    print(f"Directory: {music_dir}")
    
    if not os.path.exists(index_path):
        print(f"Error: {INDEX_FILENAME} not found.")
        return

    try:
        df = pd.read_csv(index_path)
    except:
        print("Error reading CSV.")
        return

    df_clean = df.dropna(subset=['filepath'])

    # ================= DRY RUN MODE =================
    if args.dry_run:
        print("\n=== DRY RUN: CHECKING QUALITY ONLY ===")
        bad_count = 0
        good_count = 0
        
        for index, row in tqdm(df_clean.iterrows(), total=df_clean.shape[0], unit="file"):
            rel_path = str(row['filepath']).lstrip('./')
            full_path = os.path.join(music_dir, rel_path)
            
            if not os.path.exists(full_path):
                continue
                
            is_good, reason = check_audio_quality(full_path)
            
            if not is_good:
                bad_count += 1
                print(f" [BAD] {os.path.basename(full_path)}\n      -> {reason}")
            else:
                good_count += 1

        print(f"\nDry Run Complete.")
        print(f"Good Files: {good_count}")
        print(f"Suspect Files: {bad_count}")
        return

    # ================= NORMAL MODE =================
    print("\n=== STARTING PROCESSING ===")
    print(f"Target Bitrate for non-MP3s: {args.bitrate}")
    if args.keep_bad:
        print("KEEP BAD MP3s: ON (Bad files will NOT be deleted)")
    
    stats = {'converted': 0, 'deleted_bad': 0, 'kept_bad': 0, 'renamed': 0, 'errors': 0}

    for index, row in tqdm(df_clean.iterrows(), total=df_clean.shape[0]):
        rel_path = str(row['filepath'])
        if rel_path.startswith('./'): rel_path = rel_path[2:]
        original_path = os.path.join(music_dir, rel_path)
        
        if not os.path.exists(original_path):
            continue

        artist = str(row['artist']) if not pd.isna(row['artist']) else "Unknown Artist"
        title = str(row['title']) if not pd.isna(row['title']) else "Unknown Title"
        album = str(row['album']) if not pd.isna(row['album']) else ""
        
        new_filename = f"{clean_filename(artist)} - {clean_filename(title)}.mp3"
        new_path = os.path.join(os.path.dirname(original_path), new_filename)
        file_ext = os.path.splitext(original_path)[1].lower()

        # 1. NON-MP3 (Convert to High Quality MP3)
        if file_ext != '.mp3':
            try:
                audio = AudioSegment.from_file(original_path)
                
                audio.export(
                    new_path, 
                    format="mp3", 
                    bitrate=args.bitrate,
                    tags={'artist': artist, 'title': title, 'album': album}
                )
                
                stats['converted'] += 1
                
                new_rel_path = "./" + os.path.relpath(new_path, music_dir)
                df.at[index, 'filepath'] = new_rel_path
                df.at[index, 'failurereason'] = 0
                
                if args.delete_originals and original_path != new_path:
                    os.remove(original_path)
            except Exception as e:
                df.at[index, 'failurereason'] = f"Convert Error: {e}"
                stats['errors'] += 1

        # 2. MP3 (Check Quality & Rename)
        else:
            is_good, reason = check_audio_quality(original_path)
            
            if not is_good:
                if args.keep_bad:
                    # Keep the file, but mark it in CSV and log it
                    print(f"\n[BAD QUALITY - KEPT] {os.path.basename(original_path)} ({reason})")
                    df.at[index, 'state'] = -1
                    df.at[index, 'failurereason'] = f"Bad Quality: {reason}"
                    stats['kept_bad'] += 1
                    continue # Do not rename, leave as is
                else:
                    # Delete the file
                    print(f"\n[DELETING] {os.path.basename(original_path)} ({reason})")
                    try:
                        os.remove(original_path)
                        df.at[index, 'state'] = -1
                        df.at[index, 'failurereason'] = f"Bad Quality: {reason}"
                        stats['deleted_bad'] += 1
                        continue 
                    except: pass
            
            # Rename Good MP3
            if original_path != new_path and os.path.exists(original_path):
                try:
                    shutil.move(original_path, new_path)
                    new_rel_path = "./" + os.path.relpath(new_path, music_dir)
                    df.at[index, 'filepath'] = new_rel_path
                    stats['renamed'] += 1
                except: pass

    # Save Updated Index
    df.to_csv(index_path, index=False)
    
    print("\n" + "="*30)
    print("PROCESSING COMPLETE")
    print(f"Converted:    {stats['converted']}")
    print(f"Renamed:      {stats['renamed']}")
    print(f"Deleted Bad:  {stats['deleted_bad']}")
    print(f"Kept Bad:     {stats['kept_bad']}")
    print(f"Errors:       {stats['errors']}")
    print("="*30)

if __name__ == "__main__":
    process_music_collection()