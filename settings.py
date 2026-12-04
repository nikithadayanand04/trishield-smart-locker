"""
Central configuration for the TriShield backend.

Values come from environment variables, optionally loaded from a local `.env`
file next to this script (see `.env.example`). Keep real credentials in `.env`
only: it is git-ignored and must never be committed.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(path: Path) -> None:
    """Minimal KEY=VALUE loader (no extra dependency). Real env vars win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(BASE_DIR / ".env")

# --- Hardware ---------------------------------------------------------------
# Windows: COM3 etc. macOS: /dev/cu.usbmodemXXXX. Linux: /dev/ttyACM0.
ARDUINO_PORT = os.environ.get("ARDUINO_PORT", "COM3")
BAUD_RATE = int(os.environ.get("BAUD_RATE", "9600"))
ESP32_HTTP_PORT = int(os.environ.get("ESP32_HTTP_PORT", "8080"))
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
FACE_TOLERANCE = float(os.environ.get("FACE_TOLERANCE", "0.55"))

# --- Firebase ---------------------------------------------------------------
_key = Path(os.environ.get("FIREBASE_KEY_FILE", "firebase-service-account.json"))
FIREBASE_KEY_FILE = str(_key if _key.is_absolute() else BASE_DIR / _key)
FIREBASE_DATABASE_URL = os.environ.get("FIREBASE_DATABASE_URL", "")

# --- Twilio SMS alerts -------------------------------------------------------
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_NUMBER = os.environ.get("TWILIO_NUMBER", "")
OWNER_NUMBER = os.environ.get("OWNER_NUMBER", "")          # trespass alerts
EMERGENCY_NUMBER = os.environ.get("EMERGENCY_NUMBER", "")  # duress alerts

TWILIO_ENABLED = all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_NUMBER])


def open_camera(cv2):
    """DirectShow on Windows (faster start-up), default backend elsewhere."""
    if sys.platform.startswith("win"):
        return cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    return cv2.VideoCapture(CAMERA_INDEX)
