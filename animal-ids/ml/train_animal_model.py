#!/usr/bin/env python3
"""
Train a YOLOv8 model for animal detection.

  python train_animal_model.py --demo
  python train_animal_model.py --data path/to/data.yaml --epochs 50 --imgsz 640 --output runs/train
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

import cv2
import numpy as np
import yaml


def _write_demo_dataset(root: Path, n_images: int = 10) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    img_dir = root / "images"
    lbl_dir = root / "labels"
    img_dir.mkdir(exist_ok=True)
    lbl_dir.mkdir(exist_ok=True)

    random.seed(42)
    for i in range(n_images):
        h, w = 320, 320
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        hue = (i * 37) % 180
        frame[:] = (hue, 200, 200)
        frame = cv2.cvtColor(frame, cv2.COLOR_HSV2BGR)

        x1 = random.randint(40, 120)
        y1 = random.randint(40, 120)
        x2 = random.randint(180, 280)
        y2 = random.randint(180, 280)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (50, 255, 50), -1)

        img_path = img_dir / f"demo_{i:03d}.jpg"
        cv2.imwrite(str(img_path), frame)

        cx = ((x1 + x2) / 2) / w
        cy = ((y1 + y2) / 2) / h
        bw = (x2 - x1) / w
        bh = (y2 - y1) / h
        lbl_path = lbl_dir / f"demo_{i:03d}.txt"
        lbl_path.write_text(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}\n", encoding="utf-8")

    data_yaml = root / "data.yaml"
    rel = root.resolve()
    cfg = {
        "path": str(rel),
        "train": "images",
        "val": "images",
        "nc": 1,
        "names": ["animal"],
    }
    data_yaml.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    return data_yaml


def main() -> None:
    p = argparse.ArgumentParser(description="Train YOLOv8 for animals")
    p.add_argument("--demo", action="store_true", help="Use tiny synthetic YOLO dataset")
    p.add_argument("--data", type=str, help="Path to data.yaml")
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--model", type=str, default="yolov8n.pt")
    p.add_argument("--output", type=str, default="runs/train")
    args = p.parse_args()

    from ultralytics import YOLO

    if args.demo:
        demo_root = Path(__file__).resolve().parent / "_demo_dataset"
        data_yaml = _write_demo_dataset(demo_root)
        print(f"Demo dataset written to {demo_root}")
        data_arg = str(data_yaml)
        epochs = max(1, min(args.epochs, 5))
    else:
        if not args.data:
            p.error("--data is required unless --demo is set")
        data_arg = args.data
        epochs = args.epochs

    ml_dir = Path(__file__).resolve().parent
    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = (ml_dir / out_path).resolve()
    project_dir = str(out_path.parent)
    run_name = out_path.name

    model = YOLO(args.model)
    model.train(
        data=data_arg,
        epochs=epochs,
        imgsz=args.imgsz,
        project=project_dir,
        name=run_name,
        exist_ok=True,
        verbose=True,
    )
    save_dir = Path(getattr(model.trainer, "save_dir", str(out_path)))
    best = save_dir / "weights" / "best.pt"
    if not best.is_file():
        found = list(ml_dir.glob("**/weights/best.pt"))
        best = found[0] if found else best
    print("\nTraining finished.")
    print(f"Best weights: {best.resolve()}")
    print("Set YOLO_WEIGHTS in the backend environment to this path (or copy into backend).")


if __name__ == "__main__":
    main()
