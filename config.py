"""Central configuration for the Cheating Tracking & Alert System."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ---------- Models (downloaded automatically from Google Drive) ----------
DATA_DIR = Path(os.environ.get("TEST_GUARD_DATA", BASE_DIR))
MODELS_DIR = DATA_DIR / "models"
CHEAT_MODEL = MODELS_DIR / "cheat_best.pt"        # fine-tuned YOLOv8s (5 classes)
PERSON_MODEL = MODELS_DIR / "yolov8n.pt"          # person detector
TRACKER_YAML = MODELS_DIR / "botsort_reid.yaml"   # BoT-SORT + Re-ID

DRIVE_FILES = {
    CHEAT_MODEL:  "1Q1Dw_BOUxcF1V371HA_CzncYdfboMfHH",
    PERSON_MODEL: "1luzJ0EmvAc-JMkL-A6VCwjtWOZgnIlmb",
    TRACKER_YAML: "1TQDo_Xn6tcYdt8dbGDjSyLy3Pb-4bzzH",
}

# ---------- Local storage ----------
ALERTS_DIR = DATA_DIR / "alerts"
SCREENSHOTS_DIR = ALERTS_DIR / "screenshots"
PROCESSED_DIR = ALERTS_DIR / "processed"   # annotated output videos
DB_PATH = ALERTS_DIR / "cheating_alerts.db"
ASSETS_DIR = BASE_DIR / "assets"

# ---------- Detection parameters (from the notebook's final pipeline) ----------
NORMAL_CLASS_NAMES = {"normal", "normal action", "non cheating", "noncheating"}
DEFAULT_CHEAT_CONF = 0.25
CLASS_CONF_THRESHOLDS = {
    "Phone": 0.50,
    "Cheating-Paper": 0.50,
    "Hand-Gestures": 0.30,
    "Cheating": 0.65,
}
PERSON_CONF = 0.50
IMG_SIZE = 640
PERSON_IMG_SIZE = 960  # Preserve distant students in HD recordings.

# Association (cheat box -> student box)
MIN_CONTAINMENT = 0.10
MARGIN_RATIO = 0.25
AMBIGUITY_MARGIN = 0.08
MIN_ASSOCIATION_SCORE = 0.10

# Temporal confirmation
WINDOW_SECONDS = 1.2
MIN_HITS_RATIO = 0.30
MIN_CONSECUTIVE_HITS = 3
MIN_TOTAL_HITS = 4
COOLDOWN_SECONDS = 2.0

# Colors (BGR)
GREEN = (0, 200, 0)
RED = (0, 0, 255)

# Version 1.2. Use TEST_GUARD_ENGINE=legacy for the original detector.
CLASSROOM = os.environ.get('TEST_GUARD_ENGINE', 'classroom') != 'legacy'
POSE_MODEL = MODELS_DIR / "yolo11n-pose.pt"
POSE_URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-pose.pt"
POSE_SHA256 = "869e83fcdffdc7371fa4e34cd8e51c838cc729571d1635e5141e3075e9319dc0"
