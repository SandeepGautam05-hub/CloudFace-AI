"""
Evaluation script for Section 14 (Testing & Evaluation) of the project blueprint.

Measures Precision, Recall, F1-score, and per-query latency across a consented
labeled dataset structured as:

  dataset_dir/
    person_alice/
      img1.jpg
      img2.jpg
    person_bob/
      img1.jpg
      img2.jpg

Usage:
  python scripts/evaluate.py --dataset ./sample_dataset --threshold 0.40
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.face_engine import cosine_similarity, decode_image_bytes, get_face_engine


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ArcFace precision/recall and latency")
    parser.add_argument("--dataset", required=True, help="Directory with one subfolder per identity")
    parser.add_argument("--threshold", type=float, default=0.40, help="Cosine similarity threshold")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset)
    if not dataset_dir.is_dir():
        raise SystemExit(f"Dataset directory not found: {dataset_dir}")

    engine = get_face_engine()
    engine.initialize()

    records: list[tuple[str, str, np.ndarray]] = []
    index_times_ms: list[float] = []
    exts = {".jpg", ".jpeg", ".png", ".webp"}

    for person_dir in sorted(p for p in dataset_dir.iterdir() if p.is_dir()):
        for img_path in sorted(person_dir.iterdir()):
            if img_path.suffix.lower() not in exts:
                continue
            t0 = time.perf_counter()
            bgr = decode_image_bytes(img_path.read_bytes())
            faces = engine.detect_and_embed(bgr)
            index_times_ms.append((time.perf_counter() - t0) * 1000.0)
            if not faces:
                print(f"  [WARN] No face detected in {img_path}")
                continue
            # Use largest/primary face for single-identity evaluation
            records.append((person_dir.name, img_path.name, faces[0].embedding))

    if len(records) < 2:
        raise SystemExit("Need at least 2 indexed face images to evaluate.")

    tp = fp = fn = tn = 0
    search_times_ms: list[float] = []

    for i, (label_i, _name_i, emb_i) in enumerate(records):
        t0 = time.perf_counter()
        for j, (label_j, _name_j, emb_j) in enumerate(records):
            if i == j:
                continue
            score = cosine_similarity(emb_i, emb_j)
            pred_pos = score >= args.threshold
            actual_pos = label_i == label_j
            if pred_pos and actual_pos:
                tp += 1
            elif pred_pos and not actual_pos:
                fp += 1
            elif not pred_pos and actual_pos:
                fn += 1
            else:
                tn += 1
        search_times_ms.append((time.perf_counter() - t0) * 1000.0)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    print("\n=== Evaluation Report ===")
    print(f"Images evaluated : {len(records)}")
    print(f"Threshold        : {args.threshold:.2f}")
    print(f"TP={tp} FP={fp} FN={fn} TN={tn}")
    print(f"Precision        : {precision:.4f}")
    print(f"Recall           : {recall:.4f}")
    print(f"F1 Score         : {f1:.4f}")
    print(f"Avg index time   : {np.mean(index_times_ms):.1f} ms / image")
    print(f"Avg search time  : {np.mean(search_times_ms):.2f} ms / query")


if __name__ == "__main__":
    main()
