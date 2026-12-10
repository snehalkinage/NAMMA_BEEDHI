"""Notification creation, department vacancy alerts, and retrieval helpers."""

import sqlite3
from backend.config import DEPARTMENTS
from backend.database import now_timestamps


def _dept_name(dept_id: str) -> str:
    for d in DEPARTMENTS:
        if d["id"] == dept_id:
            return d["name"]
    return dept_id or "Department"


def push_notification(
    conn: sqlite3.Connection,
    recipient_role: str,
    notif_type: str,
    title: str,
    message: str,
    recipient_user_id: int | None = None,
    complaint_id: int | None = None,
    complaint_code: str | None = None,
):
    """Insert a timestamped notification for a specific user or role broadcast."""
    utc_now, ist_now = now_timestamps()
    conn.execute(
        """
        INSERT INTO notifications (
            recipient_user_id, recipient_role, complaint_id, complaint_code,
            notif_type, title, message, is_read, created_at_utc, created_at_ist
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (recipient_user_id, recipient_role, complaint_id, complaint_code, notif_type, title, message, utc_now, ist_now),
    )


def check_and_notify_all_staff_assigned(conn: sqlite3.Connection, department_id: str):
    """Notify Admin if every approved officer in `department_id` is currently assigned."""
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN availability_status = 'vacant' THEN 1 ELSE 0 END) AS vacant_cnt
        FROM users
        WHERE role = 'department' AND approval_status = 'approved' AND department_id = ?
        """,
        (department_id,),
    ).fetchone()
    total = row["total"] or 0
    vacant_cnt = row["vacant_cnt"] or 0
    if total > 0 and vacant_cnt == 0:
        dname = _dept_name(department_id)
        push_notification(
            conn,
            recipient_role="admin",
            notif_type="all_staff_assigned",
            title=f"All Staff Assigned — {dname}",
            message=f"All {total} approved officer(s) in {dname} are currently assigned to active hazards. Zero vacant officers remain.",
        )


def notify_staff_freed(conn: sqlite3.Connection, officer_row: sqlite3.Row):
    """Notify Admin when 1 or more assigned staff members become vacant/freed."""
    dept_id = officer_row["department_id"]
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN availability_status = 'vacant' THEN 1 ELSE 0 END) AS vacant_cnt
        FROM users
        WHERE role = 'department' AND approval_status = 'approved' AND department_id = ?
        """,
        (dept_id,),
    ).fetchone()
    total = row["total"] or 0
    vacant_cnt = row["vacant_cnt"] or 0
    dname = _dept_name(dept_id)
    push_notification(
        conn,
        recipient_role="admin",
        notif_type="staff_freed",
        title=f"Officer Freed — {dname}",
        message=(
            f"{officer_row['name']} ({officer_row['designation'] or 'Officer'}) has been freed and is now VACANT. "
            f"{vacant_cnt} of {total} officer(s) are now available in {dname}."
        ),
    )


def list_notifications_for_user(conn: sqlite3.Connection, user: sqlite3.Row, limit: int = 50) -> list[dict]:
    """Return notifications addressed directly to the user or broadcast to their role."""
    rows = conn.execute(
        """
        SELECT * FROM notifications
        WHERE (recipient_user_id = ?) OR (recipient_user_id IS NULL AND recipient_role = ?)
        ORDER BY id DESC
        LIMIT ?
        """,
        (user["id"], user["role"], limit),
    ).fetchall()
    return [dict(r) for r in rows]


def mark_notifications_read(conn: sqlite3.Connection, user: sqlite3.Row, notif_id: int | None = None):
    """Mark one or all visible notifications for `user` as read."""
    if notif_id is not None:
        conn.execute(
            """
            UPDATE notifications SET is_read = 1
            WHERE id = ? AND ((recipient_user_id = ?) OR (recipient_user_id IS NULL AND recipient_role = ?))
            """,
            (notif_id, user["id"], user["role"]),
        )
    else:
        conn.execute(
            """
            UPDATE notifications SET is_read = 1
            WHERE (recipient_user_id = ?) OR (recipient_user_id IS NULL AND recipient_role = ?)
            """,
            (user["id"], user["role"]),
        )
