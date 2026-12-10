"""Application configuration, Bengaluru ward metadata, departments, and security constants."""

import os
from datetime import timezone, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
DATA_DIR = os.environ.get("NAMMA_BEEDHI_DATA", os.path.join(BASE_DIR, "data"))
UPLOADS_DIR = os.environ.get("NAMMA_BEEDHI_UPLOADS", os.path.join(BASE_DIR, "uploads"))
COMPLAINTS_UPLOAD_DIR = os.path.join(UPLOADS_DIR, "complaints")
RESOLUTIONS_UPLOAD_DIR = os.path.join(UPLOADS_DIR, "resolutions")
PROTOTYPES_UPLOAD_DIR = os.path.join(UPLOADS_DIR, "prototypes")

DB_PATH = os.environ.get("NAMMA_BEEDHI_DB", os.path.join(DATA_DIR, "namma_beedhi.db"))
HOST = os.environ.get("NAMMA_BEEDHI_HOST", "127.0.0.1")  # set to 0.0.0.0 only to share on your LAN
PORT = int(os.environ.get("NAMMA_BEEDHI_PORT", "8080"))

# Persistent secret key stored in data/.secret if not provided via env
SECRET_FILE = os.path.join(DATA_DIR, ".secret_key")

IST = timezone(timedelta(hours=5, minutes=30), name="IST")

# Role limits per requirements
MAX_ADMINS = 3
MAX_VERIFIERS = 5

# Supported UI languages (strictly English, Kannada, Hindi)
SUPPORTED_LANGUAGES = ("en", "kn", "hi")

# Optional online LLM/Vision key (if empty, 100% offline zero-shot/one-shot engine is used)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

# Allied civic departments in Bengaluru
DEPARTMENTS = [
    {
        "id": "bbmp_roads",
        "code": "BBMP-ENG",
        "name": "BBMP Road & Footpath Maintenance",
        "short_name": "BBMP Roads",
        "categories": ["pothole", "footpath"],
    },
    {
        "id": "bescom_lights",
        "code": "BESCOM-SL",
        "name": "BESCOM Streetlight & Electrical",
        "short_name": "BESCOM Streetlights",
        "categories": ["streetlight"],
    },
    {
        "id": "bbmp_swm",
        "code": "BBMP-SWM",
        "name": "BBMP Solid Waste Management",
        "short_name": "BBMP Waste",
        "categories": ["garbage"],
    },
    {
        "id": "bwssb_drainage",
        "code": "BWSSB-DRN",
        "name": "BWSSB Drainage & Waterlogging",
        "short_name": "BWSSB Drainage",
        "categories": ["drainage"],
    },
]

HAZARD_CATEGORIES = {
    "pothole": {
        "label": "Pothole / Road Crater",
        "default_department": "bbmp_roads",
        "severity": "high",
    },
    "streetlight": {
        "label": "Broken / Non-Working Streetlight",
        "default_department": "bescom_lights",
        "severity": "medium",
    },
    "garbage": {
        "label": "Garbage Pile / Illegal Dumping",
        "default_department": "bbmp_swm",
        "severity": "high",
    },
    "drainage": {
        "label": "Blocked Drain / Waterlogging",
        "default_department": "bwssb_drainage",
        "severity": "high",
    },
    "footpath": {
        "label": "Damaged Footpath / Open Slab",
        "default_department": "bbmp_roads",
        "severity": "medium",
    },
}

# Bengaluru key wards with center GPS coordinates for offline map & ward matching
BENGALURU_WARDS = [
    {"id": "indiranagar", "name": "Indiranagar (Ward 80)", "lat": 12.9784, "lng": 77.6408},
    {"id": "koramangala", "name": "Koramangala (Ward 151)", "lat": 12.9352, "lng": 77.6245},
    {"id": "jayanagar", "name": "Jayanagar (Ward 153)", "lat": 12.9308, "lng": 77.5838},
    {"id": "whitefield", "name": "Whitefield (Ward 84)", "lat": 12.9698, "lng": 77.7500},
    {"id": "malleshwaram", "name": "Malleshwaram (Ward 45)", "lat": 13.0031, "lng": 77.5643},
    {"id": "mg_road", "name": "Shivajinagar / MG Road (Ward 110)", "lat": 12.9756, "lng": 77.6066},
    {"id": "btm_layout", "name": "BTM Layout (Ward 176)", "lat": 12.9166, "lng": 77.6101},
    {"id": "hsr_layout", "name": "HSR Layout (Ward 174)", "lat": 12.9121, "lng": 77.6446},
    {"id": "rajajinagar", "name": "Rajajinagar (Ward 99)", "lat": 12.9982, "lng": 77.5530},
    {"id": "electronic_city", "name": "Electronic City Phase 1", "lat": 12.8452, "lng": 77.6602},
    {"id": "yelahanka", "name": "Yelahanka New Town (Ward 4)", "lat": 13.1007, "lng": 77.5963},
    {"id": "basavanagudi", "name": "Basavanagudi (Ward 154)", "lat": 12.9406, "lng": 77.5738},
]

# Status constants
STATUS_AI_SUPPRESSED = "ai_suppressed"
STATUS_PENDING_ADMIN = "pending_admin"
STATUS_ASSIGNED = "assigned"
STATUS_IN_PROGRESS = "in_progress"
STATUS_PENDING_VERIFICATION = "pending_verification"
STATUS_VERIFIED_CLOSED = "verified_closed"
STATUS_REWORK_REQUIRED = "rework_required"

ALL_STATUSES = {
    STATUS_AI_SUPPRESSED,
    STATUS_PENDING_ADMIN,
    STATUS_ASSIGNED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING_VERIFICATION,
    STATUS_VERIFIED_CLOSED,
    STATUS_REWORK_REQUIRED,
}


def ensure_directories():
    """Create required runtime directories if they do not exist."""
    for path in (
        DATA_DIR,
        UPLOADS_DIR,
        COMPLAINTS_UPLOAD_DIR,
        RESOLUTIONS_UPLOAD_DIR,
        PROTOTYPES_UPLOAD_DIR,
    ):
        os.makedirs(path, exist_ok=True)
