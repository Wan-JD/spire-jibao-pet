"""
Screen recognition for the desktop pet.

Pipeline:
1. Capture the screen.
2. Use YOLO, when a trained model exists, to locate UI elements.
3. OCR only cropped regions instead of blindly reading the full screen.
4. Save screenshots/debug overlays so the dataset can improve over time.

Without a YOLO model the recognizer still works in fallback mode, but it is
honest about that mode and saves material for annotation.
"""

from datetime import datetime
import json
import os
import re
from difflib import get_close_matches

import cv2
import numpy as np
import pyautogui
import pytesseract
from PIL import Image, ImageDraw

from detector import Detection, YoloDetector


PROJECT_DIR = os.path.dirname(os.path.dirname(__file__))
DATA_DIR = os.path.join(PROJECT_DIR, "data")
RAW_DIR = os.path.join(DATA_DIR, "screenshots", "raw")
DEBUG_DIR = os.path.join(DATA_DIR, "debug")

COMMON_CARDS = [
    "Strike", "Defend", "Zap", "Dualcast", "Ball Lightning", "Barrage",
    "Beam Cell", "Boot Sequence", "Claw", "Compile Driver", "Cold Snap",
    "Coolheaded", "Darkness", "Defragment", "Doom and Gloom", "Echo Form",
    "Electrodynamics", "Fission", "Force Field", "FTL", "Genetic Algorithm",
    "Glacier", "Go for the Eyes", "Hologram", "Leap", "Loop", "Machine Learning",
    "Melter", "Meteor Strike", "Overclock", "Recycle", "Reinforced Body",
    "Reprogram", "Rip and Tear", "Self Repair", "Skim", "Stack", "Streamline",
    "Sunder", "Sweeping Beam", "Tempest", "Thunder Strike", "Turbo",
    "White Noise", "All For One", "Aggregate", "Amplify", "Auto-Shields",
    "Biased Cognition", "Blizzard", "Buffer", "Capacitor", "Chaos",
    "Chill", "Consume", "Creative AI", "Double Energy", "Equilibrium",
    "Fusion", "Heatsinks", "Hello World", "Hyperbeam", "Rainbow",
    "Recursion", "Seek", "Static Discharge", "Storm", "Steam Barrier",
    "Bash", "Anger", "Body Slam", "Clash", "Cleave", "Headbutt",
    "Heavy Blade", "Iron Wave", "Pommel Strike", "Shrug It Off",
    "Spot Weakness", "Inflame", "Limit Break", "Demon Form", "Corruption",
    "Offering", "Fiend Fire", "Impervious", "Disarm", "Entrench",
    "Neutralize", "Survivor", "Acrobatics", "Backflip", "Blade Dance",
    "Bouncing Flask", "Catalyst", "Cloak and Dagger", "Dagger Spray",
    "Deadly Poison", "Footwork", "Leg Sweep", "Noxious Fumes", "Piercing Wail",
    "Terror", "Wraith Form", "Adrenaline", "After Image", "Accuracy",
]

CHARACTER_MARKERS = {
    "Defect": ["Zap", "Dualcast", "Claw", "Glacier", "Lightning", "Orb", "Cracked Core"],
    "Ironclad": ["Bash", "Demon Form", "Corruption", "Exhaust", "Strength", "Burning Blood"],
    "Silent": ["Neutralize", "Survivor", "Shiv", "Poison", "Dagger", "Ring of the Snake"],
    "Regent": ["Regent"],
    "Necrobinder": ["Necrobinder"],
}

FALLBACK_REGIONS_1080P = {
    "top": (0, 0, 1920, 180),
    "center": (250, 130, 1420, 640),
    "bottom": (0, 620, 1920, 460),
    "hp_area": (50, 925, 260, 70),
    "energy_area": (790, 810, 330, 120),
    "gold_area": (1490, 35, 230, 80),
    "floor_area": (840, 20, 240, 80),
    "draw_pile": (1560, 765, 230, 170),
    "discard_pile": (120, 765, 230, 170),
    "deck_button": (15, 20, 300, 110),
}


class ScreenRecognizer:
    """Screen recognizer using YOLO-first detection and OCR-second reading."""

    def __init__(self):
        self.last_screenshot = None
        self.last_debug_path = None
        self.last_raw_path = None
        self.game_region = None
        self.detector = YoloDetector()
        self._ensure_dirs()
        self._configure_tesseract()

    def _ensure_dirs(self):
        for path in (RAW_DIR, DEBUG_DIR, os.path.join(DATA_DIR, "labels")):
            os.makedirs(path, exist_ok=True)

    def _configure_tesseract(self):
        configured = os.getenv("TESSERACT_CMD", "").strip()
        candidates = [
            configured,
            r"D:\tesseract\tesseract.exe",
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        for candidate in candidates:
            if candidate and os.path.exists(candidate):
                pytesseract.pytesseract.tesseract_cmd = candidate
                return

    def capture_game_screen(self):
        try:
            screenshot = pyautogui.screenshot(region=self.game_region) if self.game_region else pyautogui.screenshot()
            self.last_screenshot = screenshot.convert("RGB")
            return self.last_screenshot
        except Exception as exc:
            print(f"截屏失败: {exc}")
            return None

    def capture_training_sample(self, prefix="sample"):
        screenshot = self.capture_game_screen()
        if not screenshot:
            return None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(RAW_DIR, f"{prefix}_{stamp}.png")
        screenshot.save(path)
        self.last_raw_path = path
        return path

    def recognize_game_state(self, view_hint=None, save_debug=True):
        screenshot = self.capture_game_screen()
        if not screenshot:
            return None

        detections = self.detector.detect(screenshot)
        if not detections:
            detections = self.fallback_detections(screenshot)

        regions = self.group_detections(detections)
        state = self.state_from_regions(screenshot, regions, view_hint)
        state["detector_status"] = self.detector.status
        state["detections"] = [
            {"label": d.label, "confidence": round(d.confidence, 3), "box": d.box}
            for d in detections
        ]

        if save_debug:
            state["debug_image"] = self.save_debug_overlay(screenshot, detections, state)
            self.last_debug_path = state["debug_image"]

        return state

    def state_from_regions(self, screenshot, regions, view_hint=None):
        hand_cards = self.read_card_regions(screenshot, regions.get("hand_card", []))
        choice_cards = self.read_card_regions(
            screenshot,
            regions.get("reward_card", []) + regions.get("shop_card", []),
        )

        fallback_text = self.read_fallback_text(screenshot)
        raw_text_parts = [fallback_text]
        for label in ("hp_area", "gold_area", "energy_area", "deck_button", "draw_pile", "discard_pile"):
            for box in regions.get(label, []):
                raw_text_parts.append(self.recognize_text(screenshot.crop(box), psm=7))
        raw_text = " | ".join(part for part in raw_text_parts if part)

        current_hp, max_hp = self.parse_hp(self.text_for_label(screenshot, regions, "hp_area"))

        state = {
            "phase": self.detect_phase(raw_text, view_hint, regions),
            "character": self.detect_character(" ".join(hand_cards + choice_cards + [raw_text])),
            "hand": hand_cards,
            "choices": choice_cards,
            "deck": self.parse_card_names(raw_text) if view_hint == "deck" else [],
            "draw_pile_count": self.first_number(self.text_for_label(screenshot, regions, "draw_pile")),
            "discard_pile_count": self.first_number(self.text_for_label(screenshot, regions, "discard_pile")),
            "deck_count": self.first_number(self.text_for_label(screenshot, regions, "deck_button")),
            "current_hp": current_hp,
            "max_hp": max_hp,
            "energy": self.first_number(self.text_for_label(screenshot, regions, "energy_area")),
            "gold": self.first_number(self.text_for_label(screenshot, regions, "gold_area")),
            "floor": self.first_number(self.recognize_text(self.crop_scaled(screenshot, FALLBACK_REGIONS_1080P["floor_area"]), psm=7)),
            "raw_text": raw_text[:1400],
            "debug_text": {
                "hp": self.text_for_label(screenshot, regions, "hp_area"),
                "gold": self.text_for_label(screenshot, regions, "gold_area"),
                "energy": self.text_for_label(screenshot, regions, "energy_area"),
                "draw": self.text_for_label(screenshot, regions, "draw_pile"),
                "discard": self.text_for_label(screenshot, regions, "discard_pile"),
                "deck": self.text_for_label(screenshot, regions, "deck_button"),
            },
        }
        return state

    def fallback_detections(self, screenshot):
        """Approximate boxes until a trained YOLO model exists."""
        label_map = {
            "hp_area": "hp_area",
            "energy_area": "energy_area",
            "gold_area": "gold_area",
            "draw_pile": "draw_pile",
            "discard_pile": "discard_pile",
            "deck_button": "deck_button",
        }
        detections = []
        for key, label in label_map.items():
            detections.append(Detection(label=label, confidence=0.15, box=self.scale_region(screenshot, FALLBACK_REGIONS_1080P[key])))

        # Rough hand-card placeholders. These are for debug/collection only.
        width, height = screenshot.size
        card_w = max(90, int(width * 0.09))
        card_h = max(120, int(height * 0.26))
        y1 = int(height * 0.70)
        gap = int(card_w * 0.08)
        total = 5 * card_w + 4 * gap
        x = (width - total) // 2
        for _ in range(5):
            detections.append(Detection(label="hand_card", confidence=0.05, box=(x, y1, x + card_w, min(height, y1 + card_h))))
            x += card_w + gap
        return detections

    def group_detections(self, detections):
        grouped = {}
        for detection in detections:
            grouped.setdefault(detection.label, []).append(detection.box)
        for boxes in grouped.values():
            boxes.sort(key=lambda box: (box[1], box[0]))
        return grouped

    def read_card_regions(self, screenshot, boxes):
        names = []
        for box in boxes:
            x1, y1, x2, y2 = box
            height = max(1, y2 - y1)
            title_box = (x1, y1, x2, y1 + int(height * 0.24))
            text = self.recognize_text(screenshot.crop(title_box), psm=7)
            for name in self.parse_card_names(text):
                if name not in names:
                    names.append(name)
        return names

    def read_fallback_text(self, screenshot):
        parts = []
        for key in ("top", "center", "bottom"):
            parts.append(self.recognize_text(self.crop_scaled(screenshot, FALLBACK_REGIONS_1080P[key]), psm=6))
        return " | ".join(part for part in parts if part)

    def text_for_label(self, screenshot, regions, label):
        boxes = regions.get(label)
        if boxes:
            return " ".join(self.recognize_text(screenshot.crop(box), psm=7) for box in boxes)
        if label in FALLBACK_REGIONS_1080P:
            return self.recognize_text(self.crop_scaled(screenshot, FALLBACK_REGIONS_1080P[label]), psm=7)
        return ""

    def save_debug_overlay(self, screenshot, detections, state):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        debug_path = os.path.join(DEBUG_DIR, f"debug_{stamp}.png")
        raw_path = os.path.join(RAW_DIR, f"screen_{stamp}.png")
        screenshot.save(raw_path)
        self.last_raw_path = raw_path

        image = screenshot.copy()
        draw = ImageDraw.Draw(image)
        palette = {
            "hand_card": "#2EE6FF",
            "reward_card": "#4DFF88",
            "shop_card": "#FFD166",
            "hp_area": "#FF5C7A",
            "energy_area": "#B18CFF",
            "gold_area": "#F8D94A",
            "draw_pile": "#66A6FF",
            "discard_pile": "#9AA4B2",
            "deck_button": "#FFFFFF",
        }
        for item in detections:
            color = palette.get(item.label, "#FF4DFF")
            draw.rectangle(item.box, outline=color, width=3)
            draw.text((item.box[0] + 3, item.box[1] + 3), f"{item.label} {item.confidence:.2f}", fill=color)

        summary = f"{state.get('phase')} | {state.get('character')} | hand={','.join(state.get('hand') or [])}"
        draw.rectangle((8, 8, min(image.width - 8, 900), 42), fill=(0, 0, 0))
        draw.text((16, 16), summary, fill="#FFFFFF")
        image.save(debug_path)

        meta_path = debug_path.replace(".png", ".json")
        with open(meta_path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
        return debug_path

    def preprocess_image(self, image):
        arr = np.array(image.convert("RGB"))
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        gray = cv2.resize(gray, None, fx=2.2, fy=2.2, interpolation=cv2.INTER_CUBIC)
        gray = cv2.bilateralFilter(gray, 7, 50, 50)
        sharpen = cv2.addWeighted(gray, 1.6, cv2.GaussianBlur(gray, (0, 0), 2), -0.6, 0)
        _, binary = cv2.threshold(sharpen, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return Image.fromarray(binary)

    def recognize_text(self, image, psm=6):
        try:
            processed = self.preprocess_image(image)
            candidates = []
            for config in (
                f"--oem 3 --psm {psm}",
                "--oem 3 --psm 6",
                "--oem 3 --psm 7",
            ):
                text = pytesseract.image_to_string(processed, config=config, lang="eng")
                text = self.clean_text(text)
                if text:
                    candidates.append(text)
            if not candidates:
                return ""
            return max(candidates, key=len)
        except Exception as exc:
            print(f"文字识别失败: {exc}")
            return ""

    def clean_text(self, text):
        text = text.replace("\x0c", " ")
        text = text.replace("|", " ")
        return re.sub(r"\s+", " ", text).strip()

    def crop_scaled(self, image, region_1080p):
        return image.crop(self.scale_region(image, region_1080p))

    def scale_region(self, image, region_1080p):
        width, height = image.size
        x, y, w, h = region_1080p
        sx = width / 1920
        sy = height / 1080
        return (
            max(0, int(x * sx)),
            max(0, int(y * sy)),
            min(width, int((x + w) * sx)),
            min(height, int((y + h) * sy)),
        )

    def parse_hp(self, text):
        slash = re.search(r"(\d+)\s*/\s*(\d+)", text or "")
        if slash:
            return int(slash.group(1)), int(slash.group(2))
        numbers = [int(n) for n in re.findall(r"\d+", text or "")]
        if len(numbers) >= 2:
            return numbers[0], numbers[1]
        return (numbers[0], None) if numbers else (None, None)

    def first_number(self, text):
        numbers = re.findall(r"\d+", text or "")
        return int(numbers[0]) if numbers else None

    def detect_phase(self, text, view_hint=None, regions=None):
        if view_hint in {"deck", "draw", "discard", "shop", "map", "upgrade"}:
            return view_hint
        regions = regions or {}
        if regions.get("reward_card"):
            return "card_reward"
        if regions.get("shop_card"):
            return "shop"
        if regions.get("map_node"):
            return "map"

        lower = (text or "").lower()
        phase_markers = [
            ("card_reward", ["choose a card", "skip", "card reward"]),
            ("shop", ["remove a card", "purge", "merchant", "shop"]),
            ("rest", ["rest", "smith", "recall"]),
            ("map", ["legend", "boss", "unknown", "treasure"]),
            ("event", ["proceed", "leave", "accept"]),
        ]
        for phase, markers in phase_markers:
            if any(marker in lower for marker in markers):
                return phase
        return "combat" if (regions.get("hand_card") or self.parse_card_names(text)) else "unknown"

    def parse_card_names(self, text):
        if not text:
            return []

        found = []
        lower = text.lower()
        for card in COMMON_CARDS:
            if card.lower() in lower and card not in found:
                found.append(card)

        tokens = re.findall(r"[A-Za-z][A-Za-z\- ]{2,26}", text)
        for token in tokens:
            token = token.strip()
            match = get_close_matches(token, COMMON_CARDS, n=1, cutoff=0.78)
            if match and match[0] not in found:
                found.append(match[0])

        return found[:12]

    def detect_character(self, text):
        lower = (text or "").lower()
        scores = {}
        for character, markers in CHARACTER_MARKERS.items():
            score = sum(1 for marker in markers if marker.lower() in lower)
            if score:
                scores[character] = score
        if not scores:
            return "Unknown"
        return max(scores, key=scores.get)
