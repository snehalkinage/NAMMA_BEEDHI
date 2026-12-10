"""Complaint lifecycle, unique Complaint ID generation, history logging, and role actions."""

import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone

from backend.ai_verifier import verify_hazard_submission
from backend.config import (
    COMPLAINTS_UPLOAD_DIR,
    HAZARD_CATEGORIES,
    IST,
    RESOLUTIONS_UPLOAD_DIR,
    STATUS_AI_SUPPRESSED,
    STATUS_ASSIGNED,
    STATUS_IN_PROGRESS,
    STATUS_PENDING_ADMIN,
    STATUS_PENDING_VERIFICATION,
    STATUS_REWORK_REQUIRED,
    STATUS_VERIFIED_CLOSED,
)
from backend.database import deadline_timestamps, now_timestamps
from backend.notifications import (
    check_and_notify_all_staff_assigned,
    notify_staff_freed,
    push_notification,
)


def generate_unique_complaint_code(conn: sqlite3.Connection) -> str:
    """Generate a guaranteed unique human-readable Bengaluru complaint ID (e.g. BLR-2026-000105)."""
    year = datetime.now(IST).year
    row = conn.execute("SELECT COALESCE(MAX(id), 100) + 1 AS next_id FROM complaints").fetchone()
    seq = max(101, int(row["next_id"]) + 100)
    while True:
        suffix = secrets.token_hex(1).upper()
        code = f"BLR-{year}-{seq:04d}{suffix}"
        exists = conn.execute("SELECT 1 FROM complaints WHERE complaint_code = ?", (code,)).fetchone()
        if not exists:
            return code
        seq += 1


def add_history(
    conn: sqlite3.Connection,
    complaint_id: int,
    complaint_code: str,
    action: str,
    status_after: str,
    actor: sqlite3.Row,
    notes: str,
    assigned_officer_name: str | None = None,
    assigned_officer_designation: str | None = None,
):
    """Append an immutable timestamped action record to complaint_history."""
    utc_now, ist_now = now_timestamps()
    conn.execute(
        """
        INSERT INTO complaint_history (
            complaint_id, complaint_code, action, status_after,
            actor_id, actor_name, actor_role, actor_designation,
            assigned_officer_name, assigned_officer_designation,
            notes, timestamp_utc, timestamp_ist
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            complaint_id,
            complaint_code,
            action,
            status_after,
            actor["id"],
            actor["name"],
            actor["role"],
            actor["designation"] or actor["role"].title(),
            assigned_officer_name,
            assigned_officer_designation,
            notes,
            utc_now,
            ist_now,
        ),
    )


def serialize_complaint(conn: sqlite3.Connection, row: sqlite3.Row, include_history: bool = True) -> dict:
    """Convert a complaint DB row into a rich JSON-serializable dict with history & SLA status."""
    d = dict(row)
    try:
        d["ai_scores"] = json.loads(d.get("ai_scores_json") or "{}")
    except Exception:
        d["ai_scores"] = {}
    d.pop("ai_scores_json", None)

    # Compute SLA overdue flag
    d["is_overdue"] = False
    if d.get("deadline_at_utc") and d["status"] not in (STATUS_VERIFIED_CLOSED, STATUS_AI_SUPPRESSED):
        try:
            dl = datetime.strptime(d["deadline_at_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            d["is_overdue"] = datetime.now(timezone.utc) > dl
        except Exception:
            pass

    if include_history:
        hist = conn.execute(
            "SELECT * FROM complaint_history WHERE complaint_id = ? ORDER BY id ASC",
            (d["id"],),
        ).fetchall()
        d["history"] = [dict(h) for h in hist]
    return d


def _save_upload_file(directory: str, prefix: str, filename: str, raw_bytes: bytes) -> str:
    """Persist an uploaded photo safely and return its public /uploads/... URL path."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
        ext = ".png" if raw_bytes[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg"
    safe_name = f"{prefix}_{secrets.token_hex(6)}{ext}"
    full_path = os.path.join(directory, safe_name)
    with open(full_path, "wb") as f:
        f.write(raw_bytes)
    rel_folder = os.path.basename(directory)
    return f"/uploads/{rel_folder}/{safe_name}"


def submit_complaint(
    conn: sqlite3.Connection,
    citizen: sqlite3.Row,
    category: str,
    title: str,
    description: str,
    ward: str,
    street_address: str,
    gps_lat: float,
    gps_lng: float,
    gps_accuracy_m: float | None,
    gps_source: str,
    photo_bytes: bytes,
    photo_filename: str,
    analysis_png_bytes: bytes | None = None,
) -> tuple[bool, dict]:
    """Verify via Zero-Shot/One-Shot AI and create or suppress a citizen complaint."""
    if category not in HAZARD_CATEGORIES:
        return False, {"error": "Invalid hazard category."}

    ai_result = verify_hazard_submission(
        conn=conn,
        image_bytes=photo_bytes,
        filename=photo_filename,
        claimed_category=category,
        title=title,
        description=description,
        gps_lat=gps_lat,
        gps_lng=gps_lng,
        analysis_png_bytes=analysis_png_bytes,
    )

    # Prefer EXIF GPS from photo if browser GPS was fallback and photo carries precise EXIF GPS
    exif_lat = ai_result.get("exif_info", {}).get("exif_lat")
    exif_lng = ai_result.get("exif_info", {}).get("exif_lng")
    if exif_lat is not None and exif_lng is not None and "fallback" in (gps_source or ""):
        gps_lat = exif_lat
        gps_lng = exif_lng
        gps_source = "photo_exif_gps"

    code = generate_unique_complaint_code(conn)
    photo_url = _save_upload_file(COMPLAINTS_UPLOAD_DIR, code, photo_filename, photo_bytes)
    utc_now, ist_now = now_timestamps()

    accepted = bool(ai_result["accepted"])
    effective_cat = ai_result["predicted_category"] if accepted and ai_result["predicted_category"] in HAZARD_CATEGORIES else category
    dept_id = HAZARD_CATEGORIES[effective_cat]["default_department"]
    status = STATUS_PENDING_ADMIN if accepted else STATUS_AI_SUPPRESSED

    cur = conn.execute(
        """
        INSERT INTO complaints (
            complaint_code, citizen_id, citizen_name, category, department_id, title, description,
            ward, street_address, gps_lat, gps_lng, gps_accuracy_m, gps_source,
            photo_path, photo_hash, ai_verified, ai_confidence, ai_predicted_category, ai_method,
            ai_verdict_reason, ai_scores_json, false_accusation_risk, status,
            upvotes, uploaded_at_utc, uploaded_at_ist, updated_at_utc, updated_at_ist
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
        """,
        (
            code,
            citizen["id"],
            citizen["name"],
            effective_cat,
            dept_id,
            title.strip(),
            description.strip(),
            ward.strip(),
            street_address.strip(),
            round(float(gps_lat), 6),
            round(float(gps_lng), 6),
            gps_accuracy_m,
            gps_source,
            photo_url,
            ai_result.get("photo_hash", ""),
            1 if accepted else 0,
            ai_result["confidence"],
            ai_result["predicted_category"],
            ai_result["method"],
            ai_result["reason"],
            json.dumps(ai_result.get("scores", {})),
            ai_result.get("false_accusation_risk", "low"),
            status,
            utc_now,
            ist_now,
            utc_now,
            ist_now,
        ),
    )
    cid = cur.lastrowid

    if accepted:
        add_history(
            conn,
            cid,
            code,
            "SUBMITTED_AI_VERIFIED",
            STATUS_PENDING_ADMIN,
            citizen,
            f"Submitted with GPS ({gps_lat:.6f}, {gps_lng:.6f}) at {ist_now}. {ai_result['reason']}",
        )
        push_notification(
            conn,
            recipient_role="citizen",
            recipient_user_id=citizen["id"],
            complaint_id=cid,
            complaint_code=code,
            notif_type="complaint_registered",
            title=f"Complaint Registered — {code}",
            message=f"Your {HAZARD_CATEGORIES[effective_cat]['label']} report in {ward} passed AI verification ({ai_result['confidence']}%) and is queued for Admin assignment.",
        )
        push_notification(
            conn,
            recipient_role="admin",
            complaint_id=cid,
            complaint_code=code,
            notif_type="new_complaint",
            title=f"New Verified Hazard — {code}",
            message=f"{citizen['name']} reported {HAZARD_CATEGORIES[effective_cat]['label']} at {ward} ({ai_result['confidence']}% AI confidence).",
        )
    else:
        add_history(
            conn,
            cid,
            code,
            "AI_SUPPRESSED_FALSE_CLAIM",
            STATUS_AI_SUPPRESSED,
            citizen,
            f"AI Verification suppressed submission at {ist_now}. Reason: {ai_result['reason']}",
        )
        push_notification(
            conn,
            recipient_role="citizen",
            recipient_user_id=citizen["id"],
            complaint_id=cid,
            complaint_code=code,
            notif_type="ai_suppressed",
            title=f"Submission Suppressed by AI — {code}",
            message=ai_result["reason"],
        )

    row = conn.execute("SELECT * FROM complaints WHERE id = ?", (cid,)).fetchone()
    payload = {
        "accepted": accepted,
        "ai_result": ai_result,
        "complaint": serialize_complaint(conn, row),
    }
    return accepted, payload


def assign_complaint(
    conn: sqlite3.Connection,
    admin: sqlite3.Row,
    complaint_id: int,
    officer_id: int,
    deadline_hours: int,
    notes: str = "",
) -> tuple[bool, dict]:
    """Admin assigns a verified complaint to a vacant department officer and sets SLA deadline."""
    if deadline_hours < 1 or deadline_hours > 720:
        return False, {"error": "Completion time period must be between 1 and 720 hours."}

    comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not comp:
        return False, {"error": "Complaint not found."}
    if comp["status"] == STATUS_AI_SUPPRESSED or comp["ai_verified"] == 0:
        return False, {"error": "Cannot assign an AI-suppressed false/invalid complaint."}
    if comp["status"] == STATUS_VERIFIED_CLOSED:
        return False, {"error": "Complaint is already verified and closed."}

    officer = conn.execute(
        "SELECT * FROM users WHERE id = ? AND role = 'department' AND approval_status = 'approved'",
        (officer_id,),
    ).fetchone()
    if not officer:
        return False, {"error": "Selected officer is not an approved department staff member."}
    if officer["availability_status"] != "vacant":
        return False, {"error": f"{officer['name']} is currently assigned to another active task. Select a vacant officer."}

    # If complaint was previously assigned to someone else, free the previous officer first
    prev_officer_id = comp["assigned_officer_id"]
    if prev_officer_id and prev_officer_id != officer_id:
        _release_officer_slot(conn, prev_officer_id)

    utc_now, ist_now = now_timestamps()
    dl_utc, dl_ist = deadline_timestamps(deadline_hours)
    designation = officer["designation"] or "Department Officer"

    conn.execute(
        """
        UPDATE complaints SET
            department_id = ?,
            status = ?,
            assigned_officer_id = ?,
            assigned_officer_name = ?,
            assigned_officer_designation = ?,
            assigned_by_admin_id = ?,
            deadline_hours = ?,
            deadline_at_utc = ?,
            deadline_at_ist = ?,
            updated_at_utc = ?,
            updated_at_ist = ?
        WHERE id = ?
        """,
        (
            officer["department_id"],
            STATUS_ASSIGNED,
            officer["id"],
            officer["name"],
            designation,
            admin["id"],
            deadline_hours,
            dl_utc,
            dl_ist,
            utc_now,
            ist_now,
            complaint_id,
        ),
    )

    conn.execute(
        """
        UPDATE users SET
            active_task_count = active_task_count + 1,
            availability_status = 'assigned'
        WHERE id = ?
        """,
        (officer["id"],),
    )

    extra = f" Note: {notes.strip()}" if notes.strip() else ""
    add_history(
        conn,
        complaint_id,
        comp["complaint_code"],
        "ASSIGNED_BY_ADMIN",
        STATUS_ASSIGNED,
        admin,
        f"Assigned to {officer['name']} ({designation}). Admin deadline set: {deadline_hours}h (due {dl_ist}).{extra}",
        assigned_officer_name=officer["name"],
        assigned_officer_designation=designation,
    )

    push_notification(
        conn,
        recipient_role="citizen",
        recipient_user_id=comp["citizen_id"],
        complaint_id=complaint_id,
        complaint_code=comp["complaint_code"],
        notif_type="assigned",
        title=f"Officer Assigned — {comp['complaint_code']}",
        message=f"Assigned to {officer['name']} ({designation}). Target completion set by Admin: {dl_ist}.",
    )
    push_notification(
        conn,
        recipient_role="department",
        recipient_user_id=officer["id"],
        complaint_id=complaint_id,
        complaint_code=comp["complaint_code"],
        notif_type="task_assigned",
        title=f"New Assignment — {comp['complaint_code']}",
        message=f"Admin assigned {comp['title']} ({comp['ward']}) to you. Deadline: {dl_ist}.",
    )

    # Check if ALL officers in this department are now assigned!
    check_and_notify_all_staff_assigned(conn, officer["department_id"])

    updated = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    return True, {"complaint": serialize_complaint(conn, updated)}


def _release_officer_slot(conn: sqlite3.Connection, officer_id: int):
    """Decrement active task count and mark officer vacant if 0; notify Admin when freed."""
    officer = conn.execute("SELECT * FROM users WHERE id = ?", (officer_id,)).fetchone()
    if not officer:
        return
    new_count = max(0, int(officer["active_task_count"]) - 1)
    new_avail = "vacant" if new_count == 0 else "assigned"
    was_assigned = officer["availability_status"] == "assigned"
    conn.execute(
        "UPDATE users SET active_task_count = ?, availability_status = ? WHERE id = ?",
        (new_count, new_avail, officer_id),
    )
    if was_assigned and new_avail == "vacant":
        refreshed = conn.execute("SELECT * FROM users WHERE id = ?", (officer_id,)).fetchone()
        notify_staff_freed(conn, refreshed)


def department_update_work(
    conn: sqlite3.Connection,
    dept_user: sqlite3.Row,
    complaint_id: int,
    action_type: str,
    notes: str,
    proof_bytes: bytes | None = None,
    proof_filename: str = "",
) -> tuple[bool, dict]:
    """Department staff updates progress or submits completion proof for Verifier inspection."""
    comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not comp:
        return False, {"error": "Complaint not found."}
    if comp["status"] in (STATUS_AI_SUPPRESSED, STATUS_PENDING_ADMIN, STATUS_VERIFIED_CLOSED):
        return False, {"error": f"Cannot update complaint in '{comp['status']}' state."}

    # Ensure staff belongs to this department (or is the assigned officer)
    if comp["department_id"] != dept_user["department_id"] and comp["assigned_officer_id"] != dept_user["id"]:
        return False, {"error": "Complaint belongs to another allied department."}

    utc_now, ist_now = now_timestamps()
    officer_name = comp["assigned_officer_name"] or dept_user["name"]
    officer_desig = comp["assigned_officer_designation"] or dept_user["designation"] or "Department Officer"

    if action_type == "start_work":
        conn.execute(
            "UPDATE complaints SET status = ?, updated_at_utc = ?, updated_at_ist = ? WHERE id = ?",
            (STATUS_IN_PROGRESS, utc_now, ist_now, complaint_id),
        )
        add_history(
            conn,
            complaint_id,
            comp["complaint_code"],
            "IN_PROGRESS",
            STATUS_IN_PROGRESS,
            dept_user,
            notes.strip() or f"Field crew dispatched by {officer_name} ({officer_desig}).",
            assigned_officer_name=officer_name,
            assigned_officer_designation=officer_desig,
        )
        push_notification(
            conn,
            recipient_role="citizen",
            recipient_user_id=comp["citizen_id"],
            complaint_id=complaint_id,
            complaint_code=comp["complaint_code"],
            notif_type="in_progress",
            title=f"Work Started — {comp['complaint_code']}",
            message=f"{officer_name} ({officer_desig}) has begun repair work on your complaint.",
        )
    elif action_type == "submit_completion":
        if not proof_bytes:
            return False, {"error": "Please upload an 'After Work' resolution proof photo before marking work done."}
        proof_url = _save_upload_file(RESOLUTIONS_UPLOAD_DIR, f"{comp['complaint_code']}_res", proof_filename, proof_bytes)
        conn.execute(
            """
            UPDATE complaints SET
                status = ?,
                resolution_photo_path = ?,
                resolution_notes = ?,
                resolved_at_utc = ?,
                resolved_at_ist = ?,
                updated_at_utc = ?,
                updated_at_ist = ?
            WHERE id = ?
            """,
            (
                STATUS_PENDING_VERIFICATION,
                proof_url,
                notes.strip() or "Work completed and submitted for independent verification.",
                utc_now,
                ist_now,
                utc_now,
                ist_now,
                complaint_id,
            ),
        )
        add_history(
            conn,
            complaint_id,
            comp["complaint_code"],
            "DEPT_MARKED_DONE",
            STATUS_PENDING_VERIFICATION,
            dept_user,
            f"Submitted completion proof. Remarks: {notes.strip() or 'Work completed.'} Awaiting Verifier audit.",
            assigned_officer_name=officer_name,
            assigned_officer_designation=officer_desig,
        )
        push_notification(
            conn,
            recipient_role="citizen",
            recipient_user_id=comp["citizen_id"],
            complaint_id=complaint_id,
            complaint_code=comp["complaint_code"],
            notif_type="pending_verification",
            title=f"Work Completed (Pending Verification) — {comp['complaint_code']}",
            message=f"{officer_name} ({officer_desig}) submitted completion proof. An independent Verifier will now confirm.",
        )
        push_notification(
            conn,
            recipient_role="verifier",
            complaint_id=complaint_id,
            complaint_code=comp["complaint_code"],
            notif_type="pending_verification",
            title=f"Verification Needed — {comp['complaint_code']}",
            message=f"{officer_name} marked {comp['title']} ({comp['ward']}) done. Inspect before/after proof.",
        )
    else:
        return False, {"error": "Invalid department action."}

    updated = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    return True, {"complaint": serialize_complaint(conn, updated)}


def verifier_decide(
    conn: sqlite3.Connection,
    verifier: sqlite3.Row,
    complaint_id: int,
    verdict: str,
    notes: str,
) -> tuple[bool, dict]:
    """Verifier confirms work done (frees officer + notifies admin) or flags false claim."""
    comp = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    if not comp:
        return False, {"error": "Complaint not found."}
    if comp["status"] != STATUS_PENDING_VERIFICATION:
        return False, {"error": "Only complaints in 'Pending Verification' can be verified."}

    utc_now, ist_now = now_timestamps()
    officer_name = comp["assigned_officer_name"]
    officer_desig = comp["assigned_officer_designation"]

    if verdict == "verified_done":
        conn.execute(
            """
            UPDATE complaints SET
                status = ?,
                verifier_id = ?,
                verifier_name = ?,
                verification_verdict = 'verified_done',
                verification_notes = ?,
                verified_at_utc = ?,
                verified_at_ist = ?,
                updated_at_utc = ?,
                updated_at_ist = ?
            WHERE id = ?
            """,
            (
                STATUS_VERIFIED_CLOSED,
                verifier["id"],
                verifier["name"],
                notes.strip() or "Verified genuine resolution on site.",
                utc_now,
                ist_now,
                utc_now,
                ist_now,
                complaint_id,
            ),
        )
        add_history(
            conn,
            complaint_id,
            comp["complaint_code"],
            "VERIFIED_CLOSED",
            STATUS_VERIFIED_CLOSED,
            verifier,
            f"Verifier {verifier['name']} confirmed work is genuinely done. {notes.strip()}",
            assigned_officer_name=officer_name,
            assigned_officer_designation=officer_desig,
        )

        # Free assigned officer & notify Admin!
        if comp["assigned_officer_id"]:
            _release_officer_slot(conn, comp["assigned_officer_id"])

        push_notification(
            conn,
            recipient_role="citizen",
            recipient_user_id=comp["citizen_id"],
            complaint_id=complaint_id,
            complaint_code=comp["complaint_code"],
            notif_type="verified_closed",
            title=f"Hazard Resolved & Verified — {comp['complaint_code']}",
            message=f"Independent Verifier {verifier['name']} confirmed your {comp['ward']} issue is completely fixed.",
        )
        if comp["assigned_officer_id"]:
            push_notification(
                conn,
                recipient_role="department",
                recipient_user_id=comp["assigned_officer_id"],
                complaint_id=complaint_id,
                complaint_code=comp["complaint_code"],
                notif_type="verified_closed",
                title=f"Verification Passed — {comp['complaint_code']}",
                message=f"Verifier {verifier['name']} approved your work on {comp['complaint_code']}. You are now marked vacant.",
            )

    elif verdict == "false_claim":
        conn.execute(
            """
            UPDATE complaints SET
                status = ?,
                verifier_id = ?,
                verifier_name = ?,
                verification_verdict = 'false_claim',
                verification_notes = ?,
                verified_at_utc = ?,
                verified_at_ist = ?,
                updated_at_utc = ?,
                updated_at_ist = ?
            WHERE id = ?
            """,
            (
                STATUS_REWORK_REQUIRED,
                verifier["id"],
                verifier["name"],
                notes.strip() or "False/incomplete completion claim flagged during verification.",
                utc_now,
                ist_now,
                utc_now,
                ist_now,
                complaint_id,
            ),
        )
        add_history(
            conn,
            complaint_id,
            comp["complaint_code"],
            "FALSE_CLAIM_FLAGGED",
            STATUS_REWORK_REQUIRED,
            verifier,
            f"FALSE CLAIM DETECTED by {verifier['name']}: {notes.strip() or 'Hazard still unresolved on site.'} Returned for rework.",
            assigned_officer_name=officer_name,
            assigned_officer_designation=officer_desig,
        )
        push_notification(
            conn,
            recipient_role="citizen",
            recipient_user_id=comp["citizen_id"],
            complaint_id=complaint_id,
            complaint_code=comp["complaint_code"],
            notif_type="false_claim",
            title=f"False Claim Caught — {comp['complaint_code']}",
            message=f"Verifier {verifier['name']} rejected the department's completion claim and ordered immediate rework.",
        )
        push_notification(
            conn,
            recipient_role="admin",
            complaint_id=complaint_id,
            complaint_code=comp["complaint_code"],
            notif_type="false_claim",
            title=f"ALERT: Department False Claim — {comp['complaint_code']}",
            message=f"Verifier {verifier['name']} flagged a false completion claim by {officer_name or 'department'}. Rework ordered.",
        )
        if comp["assigned_officer_id"]:
            push_notification(
                conn,
                recipient_role="department",
                recipient_user_id=comp["assigned_officer_id"],
                complaint_id=complaint_id,
                complaint_code=comp["complaint_code"],
                notif_type="false_claim",
                title=f"Rework Required (False Claim Flagged) — {comp['complaint_code']}",
                message=f"Verifier rejected completion claim: {notes.strip() or 'Incomplete fix.'}",
            )
    else:
        return False, {"error": "Verdict must be 'verified_done' or 'false_claim'."}

    updated = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    return True, {"complaint": serialize_complaint(conn, updated)}


def upvote_complaint(conn: sqlite3.Connection, user: sqlite3.Row, complaint_id: int) -> tuple[bool, dict]:
    """Allow a citizen to upvote ('Me Too') a nearby verified complaint."""
    comp = conn.execute("SELECT * FROM complaints WHERE id = ? AND ai_verified = 1", (complaint_id,)).fetchone()
    if not comp:
        return False, {"error": "Complaint not found."}
    existing = conn.execute(
        "SELECT 1 FROM complaint_upvotes WHERE complaint_id = ? AND user_id = ?",
        (complaint_id, user["id"]),
    ).fetchone()
    if existing:
        return False, {"error": "You have already upvoted this complaint."}
    _, ist_now = now_timestamps()
    conn.execute(
        "INSERT INTO complaint_upvotes (complaint_id, user_id, created_at_ist) VALUES (?, ?, ?)",
        (complaint_id, user["id"], ist_now),
    )
    conn.execute("UPDATE complaints SET upvotes = upvotes + 1 WHERE id = ?", (complaint_id,))
    add_history(
        conn,
        complaint_id,
        comp["complaint_code"],
        "CITIZEN_UPVOTE",
        comp["status"],
        user,
        f"Resident {user['name']} confirmed this hazard is still affecting the street (+1 Me Too).",
        assigned_officer_name=comp["assigned_officer_name"],
        assigned_officer_designation=comp["assigned_officer_designation"],
    )
    updated = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    return True, {"complaint": serialize_complaint(conn, updated)}
