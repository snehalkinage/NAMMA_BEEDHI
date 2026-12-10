"""HTTP REST API and static PWA file server for Namma Beedhi."""

import base64
import json
import mimetypes
import os
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from backend.ai_verifier import ensure_default_prototypes, extract_prototype_from_image
from backend.auth import create_token, decode_token, hash_password, verify_password
from backend.complaints import (
    assign_complaint,
    department_update_work,
    serialize_complaint,
    submit_complaint,
    upvote_complaint,
    verifier_decide,
)
from backend.config import (
    BENGALURU_WARDS,
    DEPARTMENTS,
    FRONTEND_DIR,
    GEMINI_API_KEY,
    HAZARD_CATEGORIES,
    HOST,
    MAX_ADMINS,
    MAX_VERIFIERS,
    PORT,
    PROTOTYPES_UPLOAD_DIR,
    STATUS_AI_SUPPRESSED,
    STATUS_PENDING_VERIFICATION,
    UPLOADS_DIR,
    ensure_directories,
)
from backend.database import get_db, init_db, now_timestamps
from backend.security import clear_setup_code, ensure_setup_code, login_limiter, setup_limiter, verify_setup_code
from backend.notifications import list_notifications_for_user, mark_notifications_read, push_notification

MAX_BODY_BYTES = 12 * 1024 * 1024  # 12 MB


def _decode_b64_bytes(data_str: str) -> bytes | None:
    """Decode raw base64 or data URL (`data:image/png;base64,...`) into bytes."""
    if not data_str or not isinstance(data_str, str):
        return None
    if "," in data_str and data_str.strip().startswith("data:"):
        data_str = data_str.split(",", 1)[1]
    try:
        return base64.b64decode(data_str, validate=False)
    except Exception:
        return None


def _public_user_dict(row) -> dict:
    """Serialize a user row without exposing password hashes."""
    d = dict(row)
    d.pop("password_hash", None)
    return d


class CivicRequestHandler(BaseHTTPRequestHandler):
    """Handles REST API endpoints and static frontend/upload assets."""

    server_version = "NammaBeedhi/1.0"

    def log_message(self, format: str, *args):
        # Clean concise server logs in VS Code terminal
        print(f"[NammaBeedhi] {self.address_string()} - {format % args}")

    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY_BYTES:
            return None
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    def _get_auth_user(self, conn):
        auth_header = self.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None
        token = auth_header[7:].strip()
        payload = decode_token(token)
        if not payload:
            return None
        user = conn.execute("SELECT * FROM users WHERE id = ?", (payload.get("uid"),)).fetchone()
        if not user or user["approval_status"] != "approved":
            return None
        return user

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path.startswith("/api/"):
            self._handle_api_get(path, query)
        elif path.startswith("/uploads/"):
            self._serve_static(UPLOADS_DIR, path[len("/uploads/"):])
        else:
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            full = os.path.realpath(os.path.join(FRONTEND_DIR, rel))
            if not os.path.isfile(full):
                rel = "index.html"
            self._serve_static(FRONTEND_DIR, rel)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if not path.startswith("/api/"):
            self._send_json(404, {"error": "Endpoint not found."})
            return
        self._handle_api_post(path)

    def _serve_static(self, root_dir: str, rel_path: str):
        real_root = os.path.realpath(root_dir)
        target = os.path.realpath(os.path.join(real_root, rel_path.lstrip("/")))
        if not target.startswith(real_root) or not os.path.isfile(target):
            self.send_error(404, "File not found")
            return
        ctype, _ = mimetypes.guess_type(target)
        if target.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif target.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif target.endswith(".json"):
            ctype = "application/json; charset=utf-8"
        elif target.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        with open(target, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        if rel_path == "sw.js":
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _handle_api_get(self, path: str, query: dict):
        with get_db() as conn:
            if path == "/api/health":
                _, ist_now = now_timestamps()
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "server_time_ist": ist_now,
                        "ai_mode": "gemini_vision_zero_shot" if GEMINI_API_KEY else "offline_zero_shot_one_shot",
                        "offline_ready": True,
                    },
                )
                return

            if path == "/api/meta":
                self._send_json(
                    200,
                    {
                        "departments": DEPARTMENTS,
                        "categories": HAZARD_CATEGORIES,
                        "wards": BENGALURU_WARDS,
                        "limits": {"max_admins": MAX_ADMINS, "max_verifiers": MAX_VERIFIERS},
                    },
                )
                return

            if path == "/api/auth/me":
                user = self._get_auth_user(conn)
                if not user:
                    self._send_json(401, {"error": "Unauthorized"})
                    return
                unread = conn.execute(
                    """
                    SELECT COUNT(*) FROM notifications
                    WHERE is_read = 0 AND ((recipient_user_id = ?) OR (recipient_user_id IS NULL AND recipient_role = ?))
                    """,
                    (user["id"], user["role"]),
                ).fetchone()[0]
                self._send_json(200, {"user": _public_user_dict(user), "unread_notifications": unread})
                return

            m_track = re.fullmatch(r"/api/complaints/track/([A-Za-z0-9\-]+)", path)
            if m_track:
                code = m_track.group(1).strip().upper()
                row = conn.execute("SELECT * FROM complaints WHERE UPPER(complaint_code) = ?", (code,)).fetchone()
                if not row:
                    self._send_json(404, {"error": f"No complaint found with ID {code}."})
                    return
                self._send_json(200, {"complaint": serialize_complaint(conn, row)})
                return

            if path == "/api/complaints":
                user = self._get_auth_user(conn)
                scope = (query.get("scope", ["public"])[0] or "public").lower()
                search = (query.get("q", [""])[0] or "").strip()
                dept_filter = (query.get("department_id", [""])[0] or "").strip()
                status_filter = (query.get("status", [""])[0] or "").strip()

                sql = "SELECT * FROM complaints WHERE 1=1"
                params: list = []

                if scope == "suppressed":
                    if not user or user["role"] not in ("admin", "citizen"):
                        self._send_json(403, {"error": "Forbidden"})
                        return
                    sql += " AND status = ?"
                    params.append(STATUS_AI_SUPPRESSED)
                    if user["role"] == "citizen":
                        sql += " AND citizen_id = ?"
                        params.append(user["id"])
                elif scope == "mine":
                    if not user:
                        self._send_json(401, {"error": "Login required"})
                        return
                    if user["role"] == "citizen":
                        sql += " AND citizen_id = ?"
                        params.append(user["id"])
                    elif user["role"] == "department":
                        sql += " AND assigned_officer_id = ?"
                        params.append(user["id"])
                    elif user["role"] == "verifier":
                        sql += " AND (status = ? OR verifier_id = ?)"
                        params.extend([STATUS_PENDING_VERIFICATION, user["id"]])
                else:
                    # Public / Admin / Aggregate Department / Verifier views exclude AI-suppressed spam unless explicitly requested
                    sql += " AND ai_verified = 1"

                if dept_filter:
                    sql += " AND department_id = ?"
                    params.append(dept_filter)
                if status_filter:
                    sql += " AND status = ?"
                    params.append(status_filter)
                if search:
                    like = f"%{search}%"
                    sql += " AND (complaint_code LIKE ? OR title LIKE ? OR ward LIKE ? OR street_address LIKE ? OR COALESCE(assigned_officer_name,'') LIKE ?)"
                    params.extend([like, like, like, like, like])

                sql += " ORDER BY id DESC LIMIT 120"
                rows = conn.execute(sql, params).fetchall()
                self._send_json(200, {"complaints": [serialize_complaint(conn, r) for r in rows]})
                return

            if path == "/api/department/staff":
                user = self._get_auth_user(conn)
                if not user or user["role"] not in ("admin", "department"):
                    self._send_json(403, {"error": "Admin or Department login required."})
                    return
                dept_filter = (query.get("department_id", [""])[0] or "").strip()
                sql = "SELECT * FROM users WHERE role = 'department' AND approval_status = 'approved'"
                params = []
                if dept_filter:
                    sql += " AND department_id = ?"
                    params.append(dept_filter)
                sql += " ORDER BY department_id ASC, availability_status DESC, name ASC"
                staff = [_public_user_dict(r) for r in conn.execute(sql, params).fetchall()]

                dept_summary = []
                for d in DEPARTMENTS:
                    members = [s for s in staff if s["department_id"] == d["id"]]
                    vacant = sum(1 for m in members if m["availability_status"] == "vacant")
                    dept_summary.append(
                        {
                            "department_id": d["id"],
                            "name": d["name"],
                            "short_name": d["short_name"],
                            "total_staff": len(members),
                            "vacant_staff": vacant,
                            "assigned_staff": len(members) - vacant,
                            "all_assigned": len(members) > 0 and vacant == 0,
                        }
                    )
                self._send_json(200, {"staff": staff, "department_summary": dept_summary})
                return

            if path == "/api/admin/registrations":
                user = self._get_auth_user(conn)
                if not user or user["role"] != "admin":
                    self._send_json(403, {"error": "Admin access required."})
                    return
                rows = conn.execute(
                    """
                    SELECT * FROM users
                    WHERE role IN ('department', 'verifier')
                    ORDER BY CASE approval_status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END, id DESC
                    """
                ).fetchall()
                self._send_json(200, {"registrations": [_public_user_dict(r) for r in rows]})
                return

            if path == "/api/notifications":
                user = self._get_auth_user(conn)
                if not user:
                    self._send_json(401, {"error": "Unauthorized"})
                    return
                notifs = list_notifications_for_user(conn, user)
                self._send_json(200, {"notifications": notifs})
                return

            if path == "/api/ai/prototypes":
                ensure_default_prototypes(conn)
                rows = conn.execute(
                    "SELECT id, label, is_hazard, source, description, image_path, created_at_ist FROM ai_prototypes ORDER BY id DESC"
                ).fetchall()
                self._send_json(200, {"prototypes": [dict(r) for r in rows]})
                return

            if path == "/api/analytics":
                rows = conn.execute(
                    "SELECT status, category, department_id, ward, gps_lat, gps_lng, complaint_code, title, ai_verified FROM complaints"
                ).fetchall()
                by_status = {}
                by_category = {}
                by_ward = {}
                suppressed_count = 0
                pins = []
                for r in rows:
                    if not r["ai_verified"]:
                        suppressed_count += 1
                        continue
                    by_status[r["status"]] = by_status.get(r["status"], 0) + 1
                    by_category[r["category"]] = by_category.get(r["category"], 0) + 1
                    by_ward[r["ward"]] = by_ward.get(r["ward"], 0) + 1
                    pins.append(
                        {
                            "complaint_code": r["complaint_code"],
                            "title": r["title"],
                            "category": r["category"],
                            "status": r["status"],
                            "ward": r["ward"],
                            "lat": r["gps_lat"],
                            "lng": r["gps_lng"],
                        }
                    )
                self._send_json(
                    200,
                    {
                        "total_verified": len(pins),
                        "suppressed_false_claims": suppressed_count,
                        "by_status": by_status,
                        "by_category": by_category,
                        "by_ward": by_ward,
                        "pins": pins,
                    },
                )
                return

            self._send_json(404, {"error": "API route not found."})

    def _handle_api_post(self, path: str):
        body = self._read_json_body()
        if body is None:
            self._send_json(400, {"error": "Invalid or oversized JSON request body."})
            return

        with get_db() as conn:
            if path == "/api/auth/register":
                role = (body.get("role") or "citizen").strip().lower()
                name = (body.get("name") or "").strip()
                email = (body.get("email") or "").strip().lower()
                phone = (body.get("phone") or "").strip()
                password = body.get("password") or ""
                ward = (body.get("ward") or "Indiranagar (Ward 80)").strip()
                dept_id = (body.get("department_id") or "").strip()
                designation = (body.get("designation") or "").strip()
                employee_id = (body.get("employee_id") or "").strip()

                if role == "admin":
                    # One-time bootstrap: the very first Admin may self-register while no Admin exists.
                    # After that, Admin self-registration is permanently blocked.
                    admin_count = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0]
                    if admin_count > 0:
                        self._send_json(403, {"error": f"Admin accounts are strictly limited (max {MAX_ADMINS}) and cannot be self-registered."})
                        return
                    # The first Admin must also present the secret setup code shown in the server console.
                    skey = f"setup:{self.client_address[0]}"
                    wait = setup_limiter.retry_after(skey)
                    if wait:
                        self._send_json(429, {"error": f"Too many wrong setup codes. Try again in {wait // 60 + 1} minute(s)."})
                        return
                    if not verify_setup_code(str(body.get("setup_code") or "")):
                        setup_limiter.fail(skey)
                        self._send_json(403, {"error": "Invalid Admin setup code. Use the code shown in the server console window."})
                        return
                    setup_limiter.reset(skey)
                if role not in ("citizen", "admin", "department", "verifier"):
                    self._send_json(400, {"error": "Invalid role selected."})
                    return
                if len(name) < 2 or "@" not in email or len(password) < 6:
                    self._send_json(400, {"error": "Provide valid name, email, and password (min 6 chars)."})
                    return
                if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                    self._send_json(409, {"error": "An account with this email already exists."})
                    return

                if role == "department":
                    valid_depts = {d["id"] for d in DEPARTMENTS}
                    if dept_id not in valid_depts or len(designation) < 2:
                        self._send_json(400, {"error": "Department staff must select a valid department and designation."})
                        return
                if role == "verifier":
                    cur_verifiers = conn.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'verifier' AND approval_status != 'rejected'"
                    ).fetchone()[0]
                    if cur_verifiers >= MAX_VERIFIERS:
                        self._send_json(400, {"error": f"Maximum Verifier limit ({MAX_VERIFIERS}) reached. Contact Admin."})
                        return
                    if not designation:
                        designation = "Civic Field Verification Officer"

                approval = "approved" if role in ("citizen", "admin") else "pending"
                if role == "citizen" and not designation:
                    designation = "Resident"
                if role == "admin" and not designation:
                    designation = "Nodal Administrator"

                utc_now, ist_now = now_timestamps()
                cur = conn.execute(
                    """
                    INSERT INTO users (
                        name, email, phone, password_hash, role, department_id, designation,
                        employee_id, ward, approval_status, availability_status, active_task_count,
                        created_at_utc, created_at_ist
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'vacant', 0, ?, ?)
                    """,
                    (
                        name,
                        email,
                        phone,
                        hash_password(password),
                        role,
                        dept_id if role == "department" else None,
                        designation,
                        employee_id or None,
                        ward,
                        approval,
                        utc_now,
                        ist_now,
                    ),
                )
                uid = cur.lastrowid
                new_user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
                if role == "admin":
                    clear_setup_code()

                if approval == "pending":
                    push_notification(
                        conn,
                        recipient_role="admin",
                        notif_type="pending_approval",
                        title=f"New {role.title()} Registration — {name}",
                        message=f"{name} ({designation}) applied for {role} access. Review and approve/reject in Admin Portal.",
                    )
                    self._send_json(
                        201,
                        {
                            "pending_approval": True,
                            "message": "Registration submitted! Admin must verify and approve your credentials before you can log in.",
                            "user": _public_user_dict(new_user),
                        },
                    )
                else:
                    token = create_token(uid, role)
                    self._send_json(
                        201,
                        {
                            "pending_approval": False,
                            "token": token,
                            "user": _public_user_dict(new_user),
                        },
                    )
                return

            if path == "/api/auth/login":
                email = (body.get("email") or "").strip().lower()
                password = body.get("password") or ""
                expected_role = (body.get("role") or "").strip().lower()
                lkey = f"login:{self.client_address[0]}:{email}"
                wait = login_limiter.retry_after(lkey)
                if wait:
                    self._send_json(429, {"error": f"Too many failed sign-in attempts. Try again in {wait // 60 + 1} minute(s)."})
                    return
                user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                if not user or not verify_password(password, user["password_hash"]):
                    login_limiter.fail(lkey)
                    self._send_json(401, {"error": "Invalid email or password."})
                    return
                login_limiter.reset(lkey)
                if expected_role and user["role"] != expected_role:
                    self._send_json(403, {"error": f"This account is registered under '{user['role']}' login, not '{expected_role}'."})
                    return
                if user["approval_status"] == "pending":
                    self._send_json(403, {"error": "Pending Admin Approval: Admin has not yet verified your registration."})
                    return
                if user["approval_status"] == "rejected":
                    self._send_json(403, {"error": "Account Declined: Admin rejected this registration request."})
                    return
                token = create_token(user["id"], user["role"])
                self._send_json(200, {"token": token, "user": _public_user_dict(user)})
                return

            # Authenticated routes below
            user = self._get_auth_user(conn)
            if not user:
                self._send_json(401, {"error": "Authentication required."})
                return

            if path == "/api/complaints":
                if user["role"] != "citizen":
                    self._send_json(403, {"error": "Only Citizens can submit street hazard complaints."})
                    return
                photo_bytes = _decode_b64_bytes(body.get("photo_b64", ""))
                if not photo_bytes:
                    self._send_json(400, {"error": "A hazard photo is mandatory."})
                    return
                analysis_bytes = _decode_b64_bytes(body.get("analysis_png_b64", ""))
                try:
                    gps_lat = float(body.get("gps_lat"))
                    gps_lng = float(body.get("gps_lng"))
                except (TypeError, ValueError):
                    self._send_json(400, {"error": "Valid GPS latitude and longitude are required."})
                    return
                acc_raw = body.get("gps_accuracy_m")
                gps_acc = float(acc_raw) if acc_raw is not None else None

                accepted, payload = submit_complaint(
                    conn=conn,
                    citizen=user,
                    category=(body.get("category") or "").strip(),
                    title=(body.get("title") or "").strip() or "Street Hazard Report",
                    description=(body.get("description") or "").strip(),
                    ward=(body.get("ward") or "Indiranagar (Ward 80)").strip(),
                    street_address=(body.get("street_address") or "Bengaluru Street").strip(),
                    gps_lat=gps_lat,
                    gps_lng=gps_lng,
                    gps_accuracy_m=gps_acc,
                    gps_source=(body.get("gps_source") or "browser_gps").strip(),
                    photo_bytes=photo_bytes,
                    photo_filename=(body.get("photo_filename") or "hazard.png").strip(),
                    analysis_png_bytes=analysis_bytes,
                )
                self._send_json(201 if accepted else 200, payload)
                return

            m_upvote = re.fullmatch(r"/api/complaints/(\d+)/upvote", path)
            if m_upvote:
                if user["role"] != "citizen":
                    self._send_json(403, {"error": "Only citizens can upvote hazards."})
                    return
                ok, payload = upvote_complaint(conn, user, int(m_upvote.group(1)))
                self._send_json(200 if ok else 400, payload)
                return

            m_assign = re.fullmatch(r"/api/complaints/(\d+)/assign", path)
            if m_assign:
                if user["role"] != "admin":
                    self._send_json(403, {"error": "Only Admin can assign officers and set completion time period."})
                    return
                try:
                    officer_id = int(body.get("officer_id"))
                    deadline_hours = int(body.get("deadline_hours"))
                except (TypeError, ValueError):
                    self._send_json(400, {"error": "Valid officer_id and deadline_hours are required."})
                    return
                ok, payload = assign_complaint(
                    conn,
                    user,
                    int(m_assign.group(1)),
                    officer_id,
                    deadline_hours,
                    body.get("notes") or "",
                )
                self._send_json(200 if ok else 400, payload)
                return

            m_dept = re.fullmatch(r"/api/complaints/(\d+)/department-update", path)
            if m_dept:
                if user["role"] != "department":
                    self._send_json(403, {"error": "Only approved Department staff can update work progress."})
                    return
                proof_bytes = _decode_b64_bytes(body.get("proof_b64", ""))
                ok, payload = department_update_work(
                    conn,
                    user,
                    int(m_dept.group(1)),
                    (body.get("action_type") or "").strip(),
                    body.get("notes") or "",
                    proof_bytes=proof_bytes,
                    proof_filename=(body.get("proof_filename") or "resolution.png").strip(),
                )
                self._send_json(200 if ok else 400, payload)
                return

            m_verify = re.fullmatch(r"/api/complaints/(\d+)/verify", path)
            if m_verify:
                if user["role"] != "verifier":
                    self._send_json(403, {"error": "Only approved Verifiers can confirm completion or flag false claims."})
                    return
                ok, payload = verifier_decide(
                    conn,
                    user,
                    int(m_verify.group(1)),
                    (body.get("verdict") or "").strip(),
                    body.get("notes") or "",
                )
                self._send_json(200 if ok else 400, payload)
                return

            m_reg = re.fullmatch(r"/api/admin/registrations/(\d+)/decision", path)
            if m_reg:
                if user["role"] != "admin":
                    self._send_json(403, {"error": "Admin access required."})
                    return
                target_id = int(m_reg.group(1))
                decision = (body.get("decision") or "").strip().lower()
                if decision not in ("approved", "rejected"):
                    self._send_json(400, {"error": "Decision must be 'approved' or 'rejected'."})
                    return
                target = conn.execute(
                    "SELECT * FROM users WHERE id = ? AND role IN ('department', 'verifier')",
                    (target_id,),
                ).fetchone()
                if not target:
                    self._send_json(404, {"error": "Registration record not found."})
                    return
                if decision == "approved" and target["role"] == "verifier":
                    approved_verifiers = conn.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'verifier' AND approval_status = 'approved' AND id != ?",
                        (target_id,),
                    ).fetchone()[0]
                    if approved_verifiers >= MAX_VERIFIERS:
                        self._send_json(400, {"error": f"Verifier cap ({MAX_VERIFIERS}) reached."})
                        return

                conn.execute(
                    "UPDATE users SET approval_status = ?, approved_by = ? WHERE id = ?",
                    (decision, user["id"], target_id),
                )
                push_notification(
                    conn,
                    recipient_role=target["role"],
                    recipient_user_id=target["id"],
                    notif_type="account_decision",
                    title=f"Account {decision.title()}",
                    message=f"Admin {user['name']} {decision} your {target['role']} login request.",
                )
                updated = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
                self._send_json(200, {"user": _public_user_dict(updated)})
                return

            if path == "/api/ai/prototypes":
                if user["role"] != "admin":
                    self._send_json(403, {"error": "Only Admin can train new One-Shot AI prototypes."})
                    return
                label = (body.get("label") or "").strip()
                is_hazard = 1 if body.get("is_hazard", True) else 0
                desc = (body.get("description") or "").strip() or f"One-shot sample for {label}"
                img_bytes = _decode_b64_bytes(body.get("photo_b64", ""))
                analysis_bytes = _decode_b64_bytes(body.get("analysis_png_b64", ""))
                if label not in HAZARD_CATEGORIES and is_hazard:
                    self._send_json(400, {"error": "Select a valid hazard category label."})
                    return
                if not img_bytes:
                    self._send_json(400, {"error": "Reference image required for One-Shot learning."})
                    return
                vec = extract_prototype_from_image(img_bytes, analysis_bytes)
                if not vec:
                    self._send_json(400, {"error": "Could not decode image pixels for One-Shot prototype."})
                    return
                ensure_directories()
                fname = f"proto_{label}_{secrets.token_hex(4)}.png"
                fpath = os.path.join(PROTOTYPES_UPLOAD_DIR, fname)
                with open(fpath, "wb") as f:
                    f.write(analysis_bytes or img_bytes)
                _, ist_now = now_timestamps()
                cur = conn.execute(
                    """
                    INSERT INTO ai_prototypes (label, is_hazard, source, description, image_path, feature_vector_json, created_by, created_at_ist)
                    VALUES (?, ?, 'admin_one_shot', ?, ?, ?, ?, ?)
                    """,
                    (label, is_hazard, desc, f"/uploads/prototypes/{fname}", json.dumps(vec), user["id"], ist_now),
                )
                self._send_json(
                    201,
                    {
                        "id": cur.lastrowid,
                        "label": label,
                        "is_hazard": is_hazard,
                        "source": "admin_one_shot",
                        "description": desc,
                        "image_path": f"/uploads/prototypes/{fname}",
                        "created_at_ist": ist_now,
                    },
                )
                return

            if path == "/api/notifications/read":
                nid = body.get("notification_id")
                mark_notifications_read(conn, user, int(nid) if nid is not None else None)
                self._send_json(200, {"ok": True})
                return

            self._send_json(404, {"error": "API route not found."})


def run_server(host: str = HOST, port: int = PORT):
    """Initialize SQLite database and run the multi-threaded HTTP server."""
    init_db()
    with get_db() as _conn:
        _has_admin = _conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0] > 0
    server = ThreadingHTTPServer((host, port), CivicRequestHandler)
    print(f"====================================================")
    print(f" Namma Beedhi — Bengaluru Civic Portal")
    print(f" Running at: http://127.0.0.1:{port}")
    print(f" AI Mode   : {'Gemini Vision Zero-Shot' if GEMINI_API_KEY else 'Offline Zero-Shot + One-Shot Engine'}")
    print(f"====================================================")
    if not _has_admin:
        print(" FIRST-TIME SETUP: no Admin exists yet.")
        print(f" Admin setup code : {ensure_setup_code()}")
        print(" Register -> Admin and enter this code. Keep it secret;")
        print(" it is deleted automatically once the Admin is created.")
        print(f"====================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()
