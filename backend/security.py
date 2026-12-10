"""Security helpers: one-time Admin setup code and brute-force (rate-limit) protection."""

import hmac
import os
import secrets
import threading
import time

from backend.config import DATA_DIR

SETUP_CODE_FILE = os.path.join(DATA_DIR, ".admin_setup_code")
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alike characters (0/O, 1/I/L)


def ensure_setup_code() -> str:
    """Return the one-time Admin setup code, creating it on first call.

    Set NAMMA_BEEDHI_ADMIN_CODE to choose your own code instead of a random one.
    The code lives only on the server (data/.admin_setup_code) and is shown in the
    server console, so only someone with access to the server machine can create the Admin.
    """
    env_code = os.environ.get("NAMMA_BEEDHI_ADMIN_CODE", "").strip()
    if env_code:
        return env_code
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(SETUP_CODE_FILE):
        with open(SETUP_CODE_FILE, "r", encoding="utf-8") as f:
            code = f.read().strip()
        if code:
            return code
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
    code = f"{raw[:5]}-{raw[5:]}"
    with open(SETUP_CODE_FILE, "w", encoding="utf-8") as f:
        f.write(code)
    try:
        os.chmod(SETUP_CODE_FILE, 0o600)
    except OSError:
        pass
    return code


def verify_setup_code(candidate: str) -> bool:
    env_code = os.environ.get("NAMMA_BEEDHI_ADMIN_CODE", "").strip()
    if env_code:
        expected = env_code
    elif os.path.exists(SETUP_CODE_FILE):
        with open(SETUP_CODE_FILE, "r", encoding="utf-8") as f:
            expected = f.read().strip()
    else:
        return False
    if not expected:
        return False
    return hmac.compare_digest(
        (candidate or "").strip().upper().encode("utf-8"), expected.upper().encode("utf-8")
    )


def clear_setup_code() -> None:
    """Destroy the code once the first Admin exists."""
    try:
        os.remove(SETUP_CODE_FILE)
    except OSError:
        pass


class RateLimiter:
    """Lock a key for `lock_seconds` after `max_failures` failures inside `window_seconds`."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 600, lock_seconds: int = 600):
        self.max_failures = max_failures
        self.window = window_seconds
        self.lock = lock_seconds
        self._fails: dict[str, list[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._mutex = threading.Lock()

    def retry_after(self, key: str) -> int:
        """Seconds remaining if the key is locked, else 0."""
        with self._mutex:
            until = self._locked_until.get(key, 0)
            remaining = int(until - time.time())
            if remaining > 0:
                return remaining
            self._locked_until.pop(key, None)
            return 0

    def fail(self, key: str) -> None:
        now = time.time()
        with self._mutex:
            hits = [t for t in self._fails.get(key, []) if now - t < self.window]
            hits.append(now)
            self._fails[key] = hits
            if len(hits) >= self.max_failures:
                self._locked_until[key] = now + self.lock
                self._fails.pop(key, None)

    def reset(self, key: str) -> None:
        with self._mutex:
            self._fails.pop(key, None)
            self._locked_until.pop(key, None)


login_limiter = RateLimiter(max_failures=5, window_seconds=600, lock_seconds=600)
setup_limiter = RateLimiter(max_failures=5, window_seconds=900, lock_seconds=900)
