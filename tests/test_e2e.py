"""End-to-end integration test suite for Namma Beedhi Bengaluru Civic Portal."""

import base64
import io
import json
import math
import os
import struct
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zlib
from http.server import ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def make_png_bytes(width: int, height: int, kind: str) -> bytes:
    """Generate synthetic PNG test images (pothole, garbage, selfie, blank)."""
    buf = bytearray(width * height * 3)
    for y in range(height):
        for x in range(width):
            idx = (y * width + x) * 3
            noise = ((x * 37 + y * 91 + (x ^ y) * 13) % 21) - 10
            if kind == "pothole":
                dx = (x - width * 0.5) / (width * 0.22)
                dy = (y - height * 0.55) / (height * 0.18)
                dist = math.sqrt(dx * dx + dy * dy) + 0.12 * math.sin(x * 0.35) * math.cos(y * 0.4)
                if dist < 0.85:
                    r, g, b = 34 + noise, 30 + noise, 28 + noise
                elif dist < 1.05:
                    r, g, b = 128 + noise, 108 + noise, 82 + noise
                else:
                    r, g, b = 82 + noise, 85 + noise, 88 + noise
            elif kind == "garbage":
                if y < height * 0.35:
                    r, g, b = 175 + noise // 2, 182 + noise // 2, 188 + noise // 2
                else:
                    sel = (x * 7 + y * 11) % 5
                    palette = [(210, 62, 55), (230, 200, 50), (65, 145, 90), (235, 235, 225), (90, 75, 58)]
                    pr, pg, pb = palette[sel]
                    r, g, b = pr + noise, pg + noise, pb + noise
            elif kind == "selfie":
                # Skin-colored portrait oval with facial features (eyes, nose, mouth)
                dx = (x - width * 0.5) / (width * 0.30)
                dy = (y - height * 0.48) / (height * 0.36)
                in_face = dx * dx + dy * dy < 1.0
                eye_l = math.hypot(x - width * 0.40, y - height * 0.40) < 4.5
                eye_r = math.hypot(x - width * 0.60, y - height * 0.40) < 4.5
                mouth = abs(x - width * 0.50) < 11 and abs(y - height * 0.62) < 2.5
                if eye_l or eye_r or mouth:
                    r, g, b = 55, 38, 32
                elif in_face:
                    r, g, b = 216 + (noise // 2), 164 + (noise // 2), 130 + (noise // 2)
                else:
                    r, g, b = 228 + (noise // 2), 215 + (noise // 2), 198 + (noise // 2)
            else:  # blank
                r, g, b = 248, 248, 248
            buf[idx] = max(0, min(255, r))
            buf[idx + 1] = max(0, min(255, g))
            buf[idx + 2] = max(0, min(255, b))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)
        raw_rows.extend(buf[y * stride : (y + 1) * stride])

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


class _InProcessDispatcher:
    """Dispatches real HTTP requests directly through CivicRequestHandler without requiring TCP sockets."""

    def __init__(self, handler_cls):
        self.handler_cls = handler_cls

    def request(self, method: str, path: str, body=None, token: str = "") -> tuple[int, dict]:
        raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(raw_body))

        h = self.handler_cls.__new__(self.handler_cls)
        h.path = path
        h.command = method
        h.request_version = "HTTP/1.1"
        h.client_address = ("127.0.0.1", 0)
        h.headers = headers
        h.rfile = io.BytesIO(raw_body)
        h.wfile = io.BytesIO()
        h._headers_buffer = []

        captured = {"status": 500}
        h.send_response = lambda code, message=None: captured.__setitem__("status", code)
        h.send_header = lambda k, v: None
        h.end_headers = lambda: None

        if method == "GET":
            h.do_GET()
        elif method == "POST":
            h.do_POST()
        else:
            raise ValueError(f"Unsupported method {method}")

        return captured["status"], json.loads(h.wfile.getvalue().decode("utf-8"))


def _live_request(base_url: str, method: str, path: str, body=None, token: str = "") -> tuple[int, dict]:
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def run_tests(live_socket: bool = False):
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["NAMMA_BEEDHI_DATA"] = os.path.join(tmpdir, "data")
        os.environ["NAMMA_BEEDHI_DB"] = os.path.join(tmpdir, "data", "test_civic.db")
        os.environ["NAMMA_BEEDHI_UPLOADS"] = os.path.join(tmpdir, "uploads")

        from backend.database import init_db
        from backend.server import CivicRequestHandler

        init_db()

        server = None
        base_url = ""
        if live_socket:
            server = ThreadingHTTPServer(("127.0.0.1", 0), CivicRequestHandler)
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            threading.Thread(target=server.serve_forever, daemon=True).start()

        dispatcher = _InProcessDispatcher(CivicRequestHandler)

        def call(method: str, path: str, body=None, token: str = "") -> tuple[int, dict]:
            if live_socket:
                return _live_request(base_url, method, path, body, token)
            return dispatcher.request(method, path, body, token)

        print(f"Running E2E tests ({'live HTTP socket' if live_socket else 'in-process HTTP handler'}) ...", flush=True)

        try:
            print("[1/7] Checking /api/health, /api/meta & clean zero-complaints initial state ...", flush=True)
            st, health = call("GET", "/api/health")
            assert st == 200 and health["offline_ready"] is True
            st, meta = call("GET", "/api/meta")
            assert st == 200 and len(meta["departments"]) == 4
            st, init_analytics = call("GET", "/api/analytics")
            assert st == 200 and init_analytics["total_verified"] == 0 and init_analytics["suppressed_false_claims"] == 0

            print("[2/7] Testing 4-tier Auth, Admin limits & Admin Approval workflow ...", flush=True)
            # Zero pre-seeded accounts: first Admin bootstraps once, a second self-register is blocked
            from backend.security import ensure_setup_code
            st, _ = call(
                "POST", "/api/auth/register",
                {"role": "admin", "name": "Intruder", "email": "intruder@x.in", "password": "Password123"}
            )
            assert st == 403, f"Admin signup without setup code must be refused, got {st}"
            st, _ = call(
                "POST", "/api/auth/register",
                {"role": "admin", "name": "Intruder", "email": "intruder@x.in", "password": "Password123", "setup_code": "WRONG-CODE1"}
            )
            assert st == 403, f"Admin signup with wrong setup code must be refused, got {st}"
            st, adm_reg = call(
                "POST", "/api/auth/register",
                {"role": "admin", "name": "Kavitha Rao", "email": "admin@bbmp.gov.in", "password": "Admin@123",
                 "setup_code": ensure_setup_code()}
            )
            assert st == 201 and adm_reg["token"], f"First-admin bootstrap failed: {adm_reg}"
            admin_token = adm_reg["token"]
            st, _ = call(
                "POST", "/api/auth/register",
                {"role": "admin", "name": "Rogue", "email": "rogue@bbmp.gov.in", "password": "Password123"}
            )
            assert st == 403, f"Expected 403 for second admin self-register, got {st}"

            st, cit_reg = call(
                "POST", "/api/auth/register",
                {"role": "citizen", "name": "Priya Nair", "email": "priya@blr.in", "phone": "+91-9900011122", "password": "Password123", "ward": "Indiranagar (Ward 80)"}
            )
            assert st == 201 and cit_reg["token"]
            citizen_token = cit_reg["token"]

            st, dept_reg = call(
                "POST", "/api/auth/register",
                {
                    "role": "department", "name": "Manjunath R", "email": "manju@bbmp.gov.in",
                    "password": "Password123", "department_id": "bbmp_roads",
                    "designation": "Ward Road Engineer", "employee_id": "ENG-555"
                }
            )
            assert st == 201 and dept_reg["pending_approval"] is True
            new_staff_id = dept_reg["user"]["id"]

            st, _ = call("POST", "/api/auth/login", {"role": "department", "email": "manju@bbmp.gov.in", "password": "Password123"})
            assert st == 403

            st, adm_login = call("POST", "/api/auth/login", {"role": "admin", "email": "admin@bbmp.gov.in", "password": "Admin@123"})
            assert st == 200

            for _ in range(5):
                st, _ = call("POST", "/api/auth/login", {"role": "citizen", "email": "priya@blr.in", "password": "bad-guess"})
                assert st == 401
            st, _ = call("POST", "/api/auth/login", {"role": "citizen", "email": "priya@blr.in", "password": "Password123"})
            assert st == 429, f"Account should be temporarily locked after 5 bad passwords, got {st}"

            st, _ = call("POST", f"/api/admin/registrations/{new_staff_id}/decision", {"decision": "approved"}, token=admin_token)
            assert st == 200
            st, _ = call("POST", "/api/auth/login", {"role": "department", "email": "manju@bbmp.gov.in", "password": "Password123"})
            assert st == 200

            # Register + approve a Solid Waste officer and a Verifier (nothing is pre-seeded)
            st, swm_reg = call(
                "POST", "/api/auth/register",
                {"role": "department", "name": "Meena Kumari", "email": "swm1@bbmp.gov.in", "password": "Dept@123",
                 "department_id": "bbmp_swm", "designation": "Sanitation Health Inspector", "employee_id": "SWM-309"}
            )
            assert st == 201 and swm_reg["pending_approval"] is True
            st, _ = call("POST", f"/api/admin/registrations/{swm_reg['user']['id']}/decision", {"decision": "approved"}, token=admin_token)
            assert st == 200
            st, ver_reg = call(
                "POST", "/api/auth/register",
                {"role": "verifier", "name": "Dr. Nandini Murthy", "email": "verifier@civicverify.in", "password": "Verify@123",
                 "designation": "Senior Civic Quality Auditor", "employee_id": "VER-01"}
            )
            assert st == 201 and ver_reg["pending_approval"] is True
            st, _ = call("POST", f"/api/admin/registrations/{ver_reg['user']['id']}/decision", {"decision": "approved"}, token=admin_token)
            assert st == 200

            print("[3/7] Testing AI Zero-Shot & One-Shot Suppression (Selfie, Blank, Prank) ...", flush=True)
            selfie_b64 = base64.b64encode(make_png_bytes(96, 96, "selfie")).decode("ascii")
            st, selfie_res = call(
                "POST", "/api/complaints",
                {
                    "category": "pothole", "title": "Road damage near park",
                    "description": "Reporting a road pothole in Indiranagar main road.",
                    "ward": "Indiranagar (Ward 80)", "street_address": "12th Main",
                    "gps_lat": 12.9781, "gps_lng": 77.6401, "gps_accuracy_m": 8,
                    "gps_source": "browser_gps", "photo_b64": selfie_b64, "photo_filename": "selfie.png"
                },
                token=citizen_token,
            )
            assert st == 200 and selfie_res["accepted"] is False, f"Selfie should be suppressed: {selfie_res}"
            assert selfie_res["ai_result"]["predicted_category"] == "selfie_portrait", selfie_res["ai_result"]

            blank_b64 = base64.b64encode(make_png_bytes(96, 96, "blank")).decode("ascii")
            st, blank_res = call(
                "POST", "/api/complaints",
                {
                    "category": "garbage", "title": "Waste dump",
                    "description": "Large garbage pile blocking the street sidewalk.",
                    "ward": "Koramangala (Ward 151)", "street_address": "80ft Road",
                    "gps_lat": 12.9351, "gps_lng": 77.6241, "gps_accuracy_m": 8,
                    "gps_source": "browser_gps", "photo_b64": blank_b64, "photo_filename": "blank.png"
                },
                token=citizen_token,
            )
            assert st == 200 and blank_res["accepted"] is False, f"Blank image should be suppressed: {blank_res}"

            print("[4/7] Testing Genuine Hazard Submission, Unique ID, GPS & Duplicate Gate ...", flush=True)
            garbage_b64 = base64.b64encode(make_png_bytes(120, 96, "garbage")).decode("ascii")
            st, ok_res = call(
                "POST", "/api/complaints",
                {
                    "category": "garbage", "title": "Overflowing garbage black-spot",
                    "description": "Plastic waste and garbage pile dumped near Ejipura bus stop.",
                    "ward": "Koramangala (Ward 151)", "street_address": "Inner Ring Rd, Ejipura",
                    "gps_lat": 12.938812, "gps_lng": 77.629114, "gps_accuracy_m": 6.5,
                    "gps_source": "browser_gps_high_accuracy", "photo_b64": garbage_b64, "photo_filename": "garbage.png"
                },
                token=citizen_token,
            )
            assert st == 201 and ok_res["accepted"] is True, f"Valid garbage hazard failed: {ok_res}"
            cid = ok_res["complaint"]["id"]
            ccode = ok_res["complaint"]["complaint_code"]

            st, dup_res = call(
                "POST", "/api/complaints",
                {
                    "category": "garbage", "title": "Same garbage dump again",
                    "description": "Duplicate photo of the garbage pile near Ejipura bus stop.",
                    "ward": "Koramangala (Ward 151)", "street_address": "Inner Ring Rd, Ejipura",
                    "gps_lat": 12.938820, "gps_lng": 77.629120, "gps_accuracy_m": 6.5,
                    "gps_source": "browser_gps_high_accuracy", "photo_b64": garbage_b64, "photo_filename": "garbage2.png"
                },
                token=citizen_token,
            )
            assert dup_res["accepted"] is False

            pothole_b64 = base64.b64encode(make_png_bytes(120, 96, "pothole")).decode("ascii")
            st, proto_res = call(
                "POST", "/api/ai/prototypes",
                {"label": "pothole", "description": "Test one-shot pothole", "is_hazard": True, "photo_b64": pothole_b64},
                token=admin_token,
            )
            assert st == 201

            print("[5/7] Testing Admin Assignment -> All-Staff-Assigned Notification ...", flush=True)
            st, staff_list = call("GET", "/api/department/staff?department_id=bbmp_swm", token=admin_token)
            assert st == 200 and len(staff_list["staff"]) == 1
            swm_officer_id = staff_list["staff"][0]["id"]

            st, assign_res = call(
                "POST", f"/api/complaints/{cid}/assign",
                {"officer_id": swm_officer_id, "deadline_hours": 16, "notes": "Clear before morning peak"},
                token=admin_token,
            )
            assert st == 200 and assign_res["complaint"]["assigned_officer_name"] == "Meena Kumari"
            assert assign_res["complaint"]["assigned_officer_designation"] == "Sanitation Health Inspector"

            st, adm_notifs = call("GET", "/api/notifications", token=admin_token)
            assert any(n["notif_type"] == "all_staff_assigned" and "Solid Waste" in n["title"] for n in adm_notifs["notifications"])

            print("[6/7] Testing Department Work Update & Verifier False-Claim Rejection ...", flush=True)
            st, swm_login = call("POST", "/api/auth/login", {"role": "department", "email": "swm1@bbmp.gov.in", "password": "Dept@123"})
            assert st == 200
            swm_token = swm_login["token"]

            st, _ = call(
                "POST", f"/api/complaints/{cid}/department-update",
                {"action_type": "start_work", "notes": "Tipper auto dispatched"},
                token=swm_token,
            )
            assert st == 200

            st, _ = call(
                "POST", f"/api/complaints/{cid}/department-update",
                {"action_type": "submit_completion", "notes": "Garbage cleared", "proof_b64": pothole_b64, "proof_filename": "proof1.png"},
                token=swm_token,
            )
            assert st == 200

            st, ver_login = call("POST", "/api/auth/login", {"role": "verifier", "email": "verifier@civicverify.in", "password": "Verify@123"})
            assert st == 200
            ver_token = ver_login["token"]

            st, false_res = call(
                "POST", f"/api/complaints/{cid}/verify",
                {"verdict": "false_claim", "notes": "Site still has uncollected waste behind pole"},
                token=ver_token,
            )
            assert st == 200 and false_res["complaint"]["status"] == "rework_required"

            print("[7/7] Testing Rework Completion, Verifier Approval, Officer Freed Alert & History ...", flush=True)
            st, _ = call(
                "POST", f"/api/complaints/{cid}/department-update",
                {"action_type": "submit_completion", "notes": "Cleaned thoroughly & bleached", "proof_b64": pothole_b64, "proof_filename": "proof2.png"},
                token=swm_token,
            )
            assert st == 200

            st, done_res = call(
                "POST", f"/api/complaints/{cid}/verify",
                {"verdict": "verified_done", "notes": "Spot clean on physical verification"},
                token=ver_token,
            )
            assert st == 200 and done_res["complaint"]["status"] == "verified_closed"

            st, adm_notifs2 = call("GET", "/api/notifications", token=admin_token)
            assert any(n["notif_type"] == "staff_freed" and "Meena Kumari" in n["message"] for n in adm_notifs2["notifications"])

            st, tracked = call("GET", f"/api/complaints/track/{ccode}")
            assert st == 200
            hist = tracked["complaint"]["history"]
            actions = [h["action"] for h in hist]
            assert "SUBMITTED_AI_VERIFIED" in actions
            assert "ASSIGNED_BY_ADMIN" in actions
            assert "FALSE_CLAIM_FLAGGED" in actions
            assert "VERIFIED_CLOSED" in actions
            assert all(h["timestamp_ist"] for h in hist)
            assert any(h["assigned_officer_name"] == "Meena Kumari" and h["assigned_officer_designation"] == "Sanitation Health Inspector" for h in hist)

            print("ALL 7 E2E TEST GROUPS PASSED SUCCESSFULLY!", flush=True)
        finally:
            if server:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    run_tests(live_socket=("--live" in sys.argv))
