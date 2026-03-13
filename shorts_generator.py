import numpy as np
import librosa
from moviepy.editor import VideoFileClip
from scipy.signal import find_peaks
import argparse
import os

# --- CONFIGURATION ---
DEFAULT_MIN_DURATION = 30
DEFAULT_MAX_DURATION = 60
ZOOM_FACTOR = 2.72
TARGET_RESOLUTION = (1080, 1920)

def crop_zoom_vertical(clip, zoom_factor=ZOOM_FACTOR):
    """
    Crops and zooms a video to 9:16 vertical format.
    """
    w, h = clip.size
    target_w, target_h = TARGET_RESOLUTION
    
    src_crop_w = target_w / zoom_factor
    src_crop_h = target_h / zoom_factor
    
    if src_crop_w > w: src_crop_w = w
    if src_crop_h > h: src_crop_h = h
        
    x1 = (w / 2) - (src_crop_w / 2)
    x2 = (w / 2) + (src_crop_w / 2)
    y1 = (h / 2) - (src_crop_h / 2)
    y2 = (h / 2) + (src_crop_h / 2)
    
    cropped_clip = clip.crop(x1=x1, y1=y1, x2=x2, y2=y2)
    final_clip = cropped_clip.resize(newsize=TARGET_RESOLUTION)
    
    return final_clip

def detect_techno_drops(y, sr, min_distance_sec=30):
    """
    Detects drops in techno music by analyzing low-frequency energy dynamics.
    Techno drops are characterized by the return of the kick drum after a breakdown.
    """
    # 1. Separate Low Frequencies (Kick/Bass)
    # Use a low-pass filter to isolate frequencies below 200Hz
    y_low = librosa.effects.preemphasis(y, coef=0.97) # Simple pre-emphasis? No, let's use stft
    
    S = np.abs(librosa.stft(y))
    freqs = librosa.fft_frequencies(sr=sr)
    
    # Define Low Band (Kick/Bass) < 250 Hz
    low_band_idx = np.where(freqs < 250)[0]
    low_energy = np.mean(S[low_band_idx, :], axis=0)
    
    # Smooth the energy curve to see the "macro" structure (breakdowns vs drops)
    # Window size of ~2 seconds
    hop_length = 512
    frames_per_sec = sr / hop_length
    smooth_window = int(2 * frames_per_sec) 
    low_energy_smooth = np.convolve(low_energy, np.ones(smooth_window)/smooth_window, mode='same')
    
    # 2. Calculate Derivative (Rate of Change)
    # We are looking for sharp INCREASES in low-frequency energy
    low_energy_diff = np.diff(low_energy_smooth)
    low_energy_diff = np.concatenate(([0], low_energy_diff)) # Pad to match length
    
    # 3. Detect Peaks in the Derivative (The "Drop")
    # Threshold: The rise must be significant relative to the average variation
    threshold = np.std(low_energy_diff) * 1.5
    
    peaks, _ = find_peaks(
        low_energy_diff, 
        height=threshold, 
        distance=int(min_distance_sec * frames_per_sec)
    )
    
    # 4. Secondary Check: Ensure the energy *after* the peak is high (sustained drop)
    # and energy *before* was lower (breakdown)
    valid_peaks = []
    times = librosa.times_like(low_energy, sr=sr, hop_length=hop_length)
    
    for p in peaks:
        # Check 5 seconds before and after
        start_check = max(0, p - int(5 * frames_per_sec))
        end_check = min(len(low_energy_smooth), p + int(5 * frames_per_sec))
        
        pre_energy = np.mean(low_energy_smooth[start_check:p])
        post_energy = np.mean(low_energy_smooth[p:end_check])
        
        # If the energy after is significantly higher than before, it's likely a drop
        if post_energy > pre_energy * 1.2:
            valid_peaks.append(p)
            
    return valid_peaks, times, low_energy_smooth

def find_optimal_segment(times, energy_curve, peak_idx, min_dur=30, max_dur=60):
    """
    Refined segment finder that centers the 'drop' but biases towards the 'after' 
    to capture the high-energy part.
    """
    peak_time = times[peak_idx]
    
    # For techno, the "drop" is the start of the energy. 
    # We want a bit of buildup (breakdown) and then the drop.
    # Let's say 30% buildup, 70% drop.
    
    target_duration = (min_dur + max_dur) / 2
    
    start_time = peak_time - (target_duration * 0.3)
    end_time = peak_time + (target_duration * 0.7)
    
    return start_time, end_time

def extract_highlights(video_path, output_folder, no_crop=False):
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    print(f"Loading audio from {video_path}...")
    y, sr = librosa.load(video_path, sr=None, mono=True)
    
    print("Analyzing audio structure (Kick/Bass dynamics)...")
    peak_frames, times, energy_curve = detect_techno_drops(y, sr, min_distance_sec=15)
    
    # Fallback: If no "drops" found (constant energy), use simple energy peaks
    if len(peak_frames) < 3:
        print("Few drops detected (hypnotic flow?). Switching to high-energy segment detection.")
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        peak_frames, _ = find_peaks(onset_env, height=np.mean(onset_env), distance=int(30 * sr/512))
        times = librosa.times_like(onset_env, sr=sr)
    
    print(f"Found {len(peak_frames)} potential energy points.")
    
    video = VideoFileClip(video_path)
    generated_count = 0
    
    # Process all detected points
    for i, peak_frame in enumerate(peak_frames):
        drop_time = times[peak_frame]
        
        start_time, end_time = find_optimal_segment(times, energy_curve, peak_frame, 
                                                  min_dur=DEFAULT_MIN_DURATION, 
                                                  max_dur=DEFAULT_MAX_DURATION)
        
        start_time = max(0, start_time)
        end_time = min(video.duration, end_time)
        
        if end_time - start_time < DEFAULT_MIN_DURATION:
            continue

        print(f"Generating Short {i+1}: {start_time:.2f}s to {end_time:.2f}s (Drop at {drop_time:.2f}s)")
        
        try:
            output_filename = os.path.join(output_folder, f"short_{i+1}_drop_{int(drop_time)}s.mp4")
            
            if os.path.exists(output_filename):
                 print(f"Skipping existing: {output_filename}")
                 continue

            subclip = video.subclip(start_time, end_time)
            
            if no_crop:
                final_clip = subclip
            else:
                final_clip = crop_zoom_vertical(subclip)
            
            final_clip.write_videofile(
                output_filename, 
                codec='libx264', 
                audio_codec='aac', 
                temp_audiofile=f'temp-audio-{i}.m4a', 
                remove_temp=True,
                preset='ultrafast', 
                threads=4,
                logger=None
            )
            generated_count += 1
            
        except Exception as e:
            print(f"Error: {e}")

    video.close()
    print(f"Done! Generated {generated_count} shorts.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("video_path")
    parser.add_argument("--output", default="shorts_output")
    parser.add_argument("--no-crop", action="store_true", help="Disable cropping and resizing (keep original aspect ratio)")
    args = parser.parse_args()
    
    if os.path.exists(args.video_path):
        extract_highlights(args.video_path, args.output, no_crop=args.no_crop)
    else:
        print("File not found.")
