#!/usr/bin/env python3
"""
Extract song names from DJ livestream video overlays using Surya OCR.

Expects a 3-line text overlay on the video:
  Line 1 = Artist
  Line 2 = Song title
  Line 3 = Label

Usage:
  python extract_songs_ocr.py "https://youtube.com/watch?v=..."
  python extract_songs_ocr.py "https://youtube.com/watch?v=..." --roi 420,440,380,190
  python extract_songs_ocr.py "https://youtube.com/watch?v=..." --interval 3 --output my_songs.csv
"""

import argparse
import csv
import os
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

import cv2
from PIL import Image
from tqdm import tqdm


def download_video(url, cache_dir="output/cache"):
    """Download video via yt-dlp. Skips if already cached."""
    import yt_dlp

    Path(cache_dir).mkdir(parents=True, exist_ok=True)

    outtmpl = os.path.join(cache_dir, "%(id)s.%(ext)s")

    # First try: get the video ID to check cache
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        info = ydl.extract_info(url, download=False)
        expected = ydl.prepare_filename({**info, "ext": "mp4"})
        if os.path.exists(expected):
            print(f"  Using cached: {expected}")
            return expected

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": False,
        "no_warnings": True,
        "merge_output_format": "mp4",
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        return ydl.prepare_filename(info)


def select_roi(video_path):
    """Show first frame and let the user draw a bounding box around the song text."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        sys.exit(f"Error: cannot open {video_path}")

    ret, frame = cap.read()
    cap.release()
    if not ret:
        sys.exit("Error: cannot read first frame")

    print("Draw a rectangle around the song text overlay, then press ENTER or SPACE.")
    roi = cv2.selectROI("Select Song Text Region", frame, fromCenter=False, showCrosshair=True)
    cv2.destroyAllWindows()

    x, y, w, h = roi
    if w == 0 or h == 0:
        sys.exit("No region selected.")

    print(f"ROI: x={x} y={y} w={w} h={h}")
    return x, y, w, h


def save_roi_preview(video_path, roi, out_path="output/cache/roi_preview.jpg"):
    """Save a cropped preview of the ROI for verification."""
    cap = cv2.VideoCapture(video_path)
    ret, frame = cap.read()
    cap.release()
    if ret:
        x, y, w, h = roi
        cropped = frame[y : y + h, x : x + w]
        cv2.imwrite(out_path, cropped)
        print(f"  ROI preview saved to {out_path}")


def load_ocr(device="mps"):
    """Load Surya detection + recognition predictors."""
    from surya.detection import DetectionPredictor
    from surya.foundation import FoundationPredictor
    from surya.recognition import RecognitionPredictor

    print(f"Loading Surya OCR models (device={device})...")
    det = DetectionPredictor(device=device)
    foundation = FoundationPredictor(device=device)
    rec = RecognitionPredictor(foundation_predictor=foundation)
    print("Models loaded.")
    return det, rec


_TAG_RE = re.compile(r"<[^>]+>")


def _clean_lines(text_lines):
    """Strip HTML/math tags from OCR output and return non-empty lines."""
    cleaned = []
    for tl in text_lines:
        text = _TAG_RE.sub("", tl.text).strip()
        if text:
            cleaned.append(text)
    return cleaned


def process_video(video_path, roi, det, rec, interval_sec=5, batch_size=32):
    """
    Walk through the video, crop each sampled frame to the ROI,
    and run Surya OCR in batches. Returns list of (timestamp, [lines]).
    """
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total_frames / fps
    x, y, w, h = roi
    frame_step = int(fps * interval_sec)
    n_samples = total_frames // frame_step

    print(f"Video: {duration:.0f}s @ {fps:.1f} fps  |  {n_samples} samples every {interval_sec}s")

    batch_imgs = []
    batch_ts = []
    all_ocr = []

    frame_idx = 0
    pbar = tqdm(total=n_samples, desc="OCR", unit="frame")

    while frame_idx < total_frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if not ret:
            break

        cropped = frame[y : y + h, x : x + w]
        pil_img = Image.fromarray(cv2.cvtColor(cropped, cv2.COLOR_BGR2RGB))
        batch_imgs.append(pil_img)
        batch_ts.append(frame_idx / fps)

        if len(batch_imgs) >= batch_size:
            results = rec(batch_imgs, det_predictor=det, math_mode=False)
            for ts, res in zip(batch_ts, results):
                lines = _clean_lines(res.text_lines)
                all_ocr.append((ts, lines))
            pbar.update(len(batch_imgs))
            batch_imgs.clear()
            batch_ts.clear()

        frame_idx += frame_step

    if batch_imgs:
        results = rec(batch_imgs, det_predictor=det, math_mode=False)
        for ts, res in zip(batch_ts, results):
            lines = _clean_lines(res.text_lines)
            all_ocr.append((ts, lines))
        pbar.update(len(batch_imgs))

    pbar.close()
    cap.release()
    return all_ocr


def detect_songs(ocr_results):
    """
    Walk through per-frame OCR results and detect song transitions.
    A new song must appear in >=2 consecutive samples to be recorded
    (filters out OCR glitches and transition frames).
    """
    songs = []
    current_song = None
    candidate = None
    candidate_count = 0

    for ts, lines in ocr_results:
        if len(lines) < 3:
            continue

        artist, title, label = lines[0], lines[1], lines[2]
        key = f"{artist} {title}".lower()

        if current_song is None:
            current_song = {
                "timestamp": ts,
                "artist": artist,
                "title": title,
                "label": label,
            }
            songs.append(current_song)
            continue

        current_key = f"{current_song['artist']} {current_song['title']}".lower()
        sim = SequenceMatcher(None, current_key, key).ratio()

        if sim >= 0.6:
            candidate = None
            candidate_count = 0
            continue

        if candidate is not None:
            cand_key = f"{candidate['artist']} {candidate['title']}".lower()
            if SequenceMatcher(None, cand_key, key).ratio() > 0.6:
                candidate_count += 1
            else:
                candidate = {
                    "timestamp": ts,
                    "artist": artist,
                    "title": title,
                    "label": label,
                }
                candidate_count = 1
        else:
            candidate = {
                "timestamp": ts,
                "artist": artist,
                "title": title,
                "label": label,
            }
            candidate_count = 1

        if candidate_count >= 2:
            current_song = candidate
            songs.append(current_song)
            candidate = None
            candidate_count = 0

    return songs


def fmt_ts(seconds):
    h, r = divmod(int(seconds), 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def main():
    parser = argparse.ArgumentParser(
        description="Extract song names from DJ livestream overlays using Surya OCR"
    )
    parser.add_argument("url", help="YouTube URL to process")
    parser.add_argument(
        "--roi",
        type=str,
        default=None,
        help="ROI as x,y,w,h (e.g. 420,440,380,190). If omitted, opens interactive selector.",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=5,
        help="Seconds between frame samples (default: 5)",
    )
    parser.add_argument(
        "--output", default="songs.csv", help="Output CSV path (default: songs.csv)"
    )
    parser.add_argument(
        "--batch-size", type=int, default=32, help="OCR batch size (default: 32)"
    )
    args = parser.parse_args()

    # 1. Download
    print("\n[1/4] Downloading video...")
    video_path = download_video(args.url)
    print(f"  -> {video_path}\n")

    # 2. ROI selection
    if args.roi:
        parts = [int(x.strip()) for x in args.roi.split(",")]
        if len(parts) != 4:
            sys.exit("Error: --roi must be x,y,w,h (4 comma-separated integers)")
        roi = tuple(parts)
        print(f"[2/4] Using ROI: x={roi[0]} y={roi[1]} w={roi[2]} h={roi[3]}")
    else:
        print("[2/4] Select the song text region on the video frame...")
        roi = select_roi(video_path)

    save_roi_preview(video_path, roi)

    # 3. OCR
    print("\n[3/4] Running OCR...")
    det, rec = load_ocr()
    ocr_results = process_video(
        video_path, roi, det, rec, args.interval, args.batch_size
    )

    # 4. Detect songs and output
    print("\n[4/4] Detecting song changes...")
    songs = detect_songs(ocr_results)

    if not songs:
        print("No songs detected. Try adjusting the ROI or using a shorter interval.")
        sys.exit(1)

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["timestamp", "artist", "title", "label"])
        writer.writeheader()
        for s in songs:
            writer.writerow(
                {
                    "timestamp": fmt_ts(s["timestamp"]),
                    "artist": s["artist"],
                    "title": s["title"],
                    "label": s["label"],
                }
            )

    print(f"\n{'=' * 70}")
    print(f"  DETECTED SONGS ({len(songs)})")
    print(f"{'=' * 70}")
    for i, s in enumerate(songs, 1):
        print(
            f"  {i:3d}. [{fmt_ts(s['timestamp'])}]  "
            f"{s['artist']} - {s['title']}  ({s['label']})"
        )
    print(f"{'=' * 70}")
    print(f"  Saved to: {os.path.abspath(args.output)}\n")


if __name__ == "__main__":
    main()
