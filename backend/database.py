"""SQLite database connection, schema initialization, timestamps, (no pre-seeded data)."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from backend.config import DB_PATH, IST, ensure_directories


def now_timestamps(offset_hours: float = 0.0) -> tuple[str, str]:
    """Return (utc_iso, ist_formatted) timestamps, optionally shifted by offset_hours."""
    dt_utc = datetime.now(timezone.utc) + timedelta(hours=offset_hours)
    dt_ist = dt_utc.astimezone(IST)
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), dt_ist.strftime("%Y-%m-%d %H:%M:%S IST")


def deadline_timestamps(hours: int) -> tuple[str, str]:
    """Return (utc_iso, ist_formatted) for a deadline `hours` from now."""
    return now_timestamps(offset_hours=float(hours))


@contextmanager
def get_db():
    """Yield a SQLite connection configured with Row factory and foreign keys."""
    ensure_directories()
    conn = sqlite3.connect(DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create tables if needed and seed initial role accounts (no pre-defined complaints)."""
    ensure_directories()
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('citizen', 'admin', 'department', 'verifier')),
                department_id TEXT,
                designation TEXT,
                employee_id TEXT,
                ward TEXT,
                approval_status TEXT NOT NULL DEFAULT 'approved' CHECK(approval_status IN ('pending', 'approved', 'rejected')),
                availability_status TEXT NOT NULL DEFAULT 'vacant' CHECK(availability_status IN ('vacant', 'assigned')),
                active_task_count INTEGER NOT NULL DEFAULT 0,
                approved_by INTEGER,
                created_at_utc TEXT NOT NULL,
                created_at_ist TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS complaints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_code TEXT UNIQUE NOT NULL,
                citizen_id INTEGER NOT NULL,
                citizen_name TEXT NOT NULL,
                category TEXT NOT NULL,
                department_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                ward TEXT NOT NULL,
                street_address TEXT NOT NULL,
                gps_lat REAL NOT NULL,
                gps_lng REAL NOT NULL,
                gps_accuracy_m REAL,
                gps_source TEXT NOT NULL,
                photo_path TEXT NOT NULL,
                photo_hash TEXT,
                ai_verified INTEGER NOT NULL DEFAULT 0,
                ai_confidence REAL NOT NULL DEFAULT 0.0,
                ai_predicted_category TEXT,
                ai_method TEXT,
                ai_verdict_reason TEXT,
                ai_scores_json TEXT,
                false_accusation_risk TEXT NOT NULL DEFAULT 'low',
                status TEXT NOT NULL,
                assigned_officer_id INTEGER,
                assigned_officer_name TEXT,
                assigned_officer_designation TEXT,
                assigned_by_admin_id INTEGER,
                deadline_hours INTEGER,
                deadline_at_utc TEXT,
                deadline_at_ist TEXT,
                resolution_photo_path TEXT,
                resolution_notes TEXT,
                resolved_at_utc TEXT,
                resolved_at_ist TEXT,
                verifier_id INTEGER,
                verifier_name TEXT,
                verification_verdict TEXT,
                verification_notes TEXT,
                verified_at_utc TEXT,
                verified_at_ist TEXT,
                upvotes INTEGER NOT NULL DEFAULT 1,
                uploaded_at_utc TEXT NOT NULL,
                uploaded_at_ist TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                updated_at_ist TEXT NOT NULL,
                FOREIGN KEY (citizen_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS complaint_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                complaint_id INTEGER NOT NULL,
                complaint_code TEXT NOT NULL,
                action TEXT NOT NULL,
                status_after TEXT NOT NULL,
                actor_id INTEGER,
                actor_name TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                actor_designation TEXT,
                assigned_officer_name TEXT,
                assigned_officer_designation TEXT,
                notes TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                timestamp_ist TEXT NOT NULL,
                FOREIGN KEY (complaint_id) REFERENCES complaints(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recipient_user_id INTEGER,
                recipient_role TEXT NOT NULL,
                complaint_id INTEGER,
                complaint_code TEXT,
                notif_type TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                created_at_ist TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ai_prototypes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL,
                is_hazard INTEGER NOT NULL DEFAULT 1,
                source TEXT NOT NULL DEFAULT 'builtin',
                description TEXT,
                image_path TEXT,
                feature_vector_json TEXT NOT NULL,
                created_by INTEGER,
                created_at_ist TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS complaint_upvotes (
                complaint_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at_ist TEXT NOT NULL,
                PRIMARY KEY (complaint_id, user_id)
            );
            """
        )

        # No accounts, complaints or alerts are pre-seeded: the portal starts completely empty.
        # The first Admin is created through the one-time bootstrap registration (see server.py).
