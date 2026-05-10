"""
YOLO UI element detector.

YOLO is used for locating UI elements. OCR remains responsible for reading card
names, numbers, and event text from the cropped regions.
"""

from dataclasses import dataclass
import os

from PIL import Image


DEFAULT_MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "models",
    "sts2_ui_yolo.pt",
)
YOLO_CONFIG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".ultralytics")
os.makedirs(YOLO_CONFIG_DIR, exist_ok=True)
os.environ.setdefault("YOLO_CONFIG_DIR", YOLO_CONFIG_DIR)

DETECTION_CLASSES = [
    "hand_card",
    "reward_card",
    "shop_card",
    "deck_button",
    "draw_pile",
    "discard_pile",
    "relic",
    "potion",
    "map_node",
    "hp_area",
    "gold_area",
    "energy_area",
    "enemy_intent",
]


@dataclass
class Detection:
    label: str
    confidence: float
    box: tuple[int, int, int, int]


class YoloDetector:
    """Lazy optional wrapper around ultralytics YOLO."""

    def __init__(self, model_path=DEFAULT_MODEL_PATH, confidence=0.35):
        self.model_path = model_path
        self.confidence = confidence
        self.available = False
        self.status = "YOLO model not found"
        self.model = None
        self.names = {}
        self._load()

    def _load(self):
        if not os.path.exists(self.model_path):
            self.status = f"YOLO model not found: {self.model_path}"
            return
        try:
            from ultralytics import YOLO

            self.model = YOLO(self.model_path)
            self.names = self.model.names or {}
            self.available = True
            self.status = f"YOLO ready: {self.model_path}"
        except Exception as exc:
            self.status = f"YOLO unavailable: {exc}"
            self.available = False

    def detect(self, image: Image.Image):
        if not self.available:
            return []

        result = self.model.predict(image, conf=self.confidence, verbose=False)[0]
        detections = []
        for box in result.boxes:
            cls_id = int(box.cls[0])
            label = self.names.get(cls_id, str(cls_id))
            confidence = float(box.conf[0])
            x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
            detections.append(Detection(label=label, confidence=confidence, box=(x1, y1, x2, y2)))

        detections.sort(key=lambda item: (item.box[1], item.box[0]))
        return detections
