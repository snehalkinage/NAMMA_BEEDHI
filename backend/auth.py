"""Authentication, password hashing, HMAC token signing, and role-based access helpers."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from backend.config import SECRET_FILE, ensure_directories


def _load_secret() -> bytes:
    """Load or generate a persistent server HMAC secret key."""
    env_secret = os.environ.get("NAMMA_BEEDHI_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    ensure_directories()
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "rb") as f:
            raw = f.read().strip()
            if len(raw) >= 32:
                return raw
    key = secrets.token_hex(32).encode("utf-8")
    with open(SECRET_FILE, "wb") as f:
        f.write(key)
    return key


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a 16-byte random salt."""
    if not salt:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        algo, salt, _ = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt)
        return hmac.compare_digest(candidate, stored_hash)
    except ValueError:
        return False


def create_token(user_id: int, role: str, ttl_seconds: int = 86400 * 7) -> str:
    """Create a signed HMAC-SHA256 bearer token."""
    payload = {
        "uid": user_id,
        "role": role,
        "iat": int(time.time()),
        "exp": int(time.time()) + ttl_seconds,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(_load_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def decode_token(token: str) -> dict | None:
    """Validate and decode a bearer token. Returns payload dict or None."""
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.strip().split(".", 1)
        expected_sig = hmac.new(_load_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(sig_b64, expected_b64):
            return None
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None
