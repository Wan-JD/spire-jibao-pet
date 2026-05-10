"""Train the STS2 UI detector.

Usage:
    python tools/train_yolo.py
"""

from pathlib import Path
import os


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "dataset.yaml"
OUT = ROOT / "models"
YOLO_CONFIG_DIR = ROOT / ".ultralytics"
YOLO_CONFIG_DIR.mkdir(exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", str(YOLO_CONFIG_DIR))

from ultralytics import YOLO


def main():
    OUT.mkdir(exist_ok=True)
    model = YOLO("yolo11n.pt")
    result = model.train(
        data=str(DATASET),
        epochs=80,
        imgsz=1280,
        batch=-1,
        project=str(OUT),
        name="sts2_ui_train",
        exist_ok=True,
    )
    best = Path(result.save_dir) / "weights" / "best.pt"
    target = OUT / "sts2_ui_yolo.pt"
    if best.exists():
        target.write_bytes(best.read_bytes())
        print(f"Saved {target}")


if __name__ == "__main__":
    main()
