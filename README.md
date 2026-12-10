# Namma Beedhi (ನಮ್ಮ ಬೀದಿ / हमारा मोहल्ला) — Bengaluru Civic Hazard Portal

A full-stack, offline-capable, multilingual (English, Kannada, Hindi) web application built for Bengaluru street hazard reporting, AI verification, departmental resolution, and independent field verification.

## Quick Start in VS Code

1. Open this folder in **VS Code**.
2. Press **`F5`** (or run `run.bat` / `.\run.ps1` in the VS Code Integrated Terminal).
3. Open **http://127.0.0.1:8080** in your desktop or mobile browser.
4. To run the automated end-to-end test suite:
   - Run `.\run.ps1 -Test` (or select **Run Automated E2E Tests** in VS Code Run & Debug).

> Zero external `pip` or `npm` installations required — runs cleanly on Python 3 standard library + SQLite + Progressive Web App (Service Worker + IndexedDB).

## Project Structure

```text
hackathon/
├── .vscode/
│   ├── launch.json          # F5 Run & Debug configurations
│   ├── settings.json        # VS Code Python interpreter settings
│   └── tasks.json           # Build & Test tasks
├── backend/
│   ├── app.py               # Entry point
│   ├── config.py            # Bengaluru wards, departments, role limits, statuses
│   ├── database.py          # SQLite schema & seeded Bengaluru demo dataset
│   ├── security.py          # Admin setup code + brute-force lockout
│   ├── auth.py              # PBKDF2-SHA256 passwords & HMAC-SHA256 token auth
│   ├── ai_verifier.py       # Offline Zero-Shot & One-Shot vision + anti-false-claim engine
│   ├── notifications.py     # Citizen, Admin (all-assigned & staff-freed), Dept & Verifier alerts
│   ├── complaints.py        # Unique IDs, GPS, timestamped audit history, workflow state machine
│   └── server.py            # Multi-threaded HTTP REST API & static PWA server
├── frontend/
│   ├── index.html           # Responsive 4-tier portal UI (Phone + Desktop)
│   ├── manifest.json        # PWA install manifest
│   ├── sw.js                # Service Worker for offline shell caching
│   ├── css/styles.css       # Civic UI theme & responsive grids
│   └── js/
│       ├── i18n.js          # English, Kannada (ಕನ್ನಡ), Hindi (हिन्दी) + Read Aloud (TTS)
│       ├── offline.js       # IndexedDB offline report queue & auto-sync
│       ├── map.js           # Offline Bengaluru Ward Map + GPS & EXIF GPS reader
│       ├── api.js           # REST client + normalized Canvas image payload builder
│       └── app.js           # Application controller for all 4 roles
├── tests/
│   └── test_e2e.py          # End-to-end automated verification suite
├── data/                    # SQLite database (auto-created on first run)
├── uploads/                 # Citizen hazard photos, resolution proofs & one-shot prototypes
├── run.bat                  # Windows launcher
└── run.ps1                  # PowerShell launcher & test runner
```

## 4-Level Access (No Pre-Made Accounts)

The portal starts **completely empty**: no accounts, no complaints, no alerts.

| Level | How to get access |
| :--- | :--- |
| **2. Admin** | The **first** Admin registers once and must enter the **Admin Setup Code** printed in the server console window. The code is deleted after use, and further Admin self-registration is blocked (`MAX_ADMINS = 3`). |
| **1. Citizen** | Unlimited self-registration, instant access. |
| **3. Department** | Self-register, then Admin approval is required. |
| **4. Verifier** | Self-register (`MAX_VERIFIERS = 5`), then Admin approval is required. |

**First run:** start the server, copy the `Admin setup code` from the console, register the Admin with it, then register/approve Department staff and Verifiers.

### Security notes
- The server listens on `127.0.0.1` (this computer only) by default. To share on your LAN/phone, set `NAMMA_BEEDHI_HOST=0.0.0.0` - register your Admin **before** doing this.
- Optional: choose your own setup code with `NAMMA_BEEDHI_ADMIN_CODE`.
- 5 wrong passwords lock that account/IP for 10 minutes; 5 wrong setup codes lock for 15 minutes.
- Passwords use PBKDF2-SHA256; sessions use HMAC-signed tokens. Use HTTPS (e.g. a reverse proxy) if you deploy publicly.

### Admin helper scripts (stop the server first; on Windows use `py -3`)
| Script | What it does |
| :--- | :--- |
| `list_users.py` | Show every account, grouped by role, with badge IDs |
| `delete_user.py <email>` / `--all` | Delete one login, or every login |
| `change_email.py <old> <new>` | Change an account's login email |
| `reset_password.py <email> <new_pw>` | Set a new password |
| `reset_all_data.py` | Wipe database + photos completely |

To wipe everything and start fresh: stop the server, delete `data/namma_beedhi.db` and the contents of `uploads/`, then run again.

## Key Implemented Capabilities

- **Zero-Shot & One-Shot AI Verification (`backend/ai_verifier.py`)**: Runs 100% offline to block selfies/portraits (YCbCr skin chrominance gate), blank/blurry frames, screenshots, duplicate spam (`dHash`), and false accusations while scoring genuine potholes, broken streetlights, garbage piles, drainage overflows, and broken footpaths. Admins can teach new patterns with **1 reference image** (One-Shot Trainer). Optionally supports `GEMINI_API_KEY` when online.
- **Exact GPS + EXIF + IST Timestamps**: Captures high-accuracy browser GPS (with JPEG EXIF GPS extraction and offline Bengaluru map pin fallback) and logs every action in IST (`Asia/Kolkata`).
- **Admin-Only Deadlines & Staffing Alerts**: Only Admin sets the SLA completion hours and assigns vacant officers. Automatically alerts Admin when **all staff in a department are assigned** and when **1 or more officers become freed**.
- **Independent Verifier Anti-False-Claim Audit**: Departments cannot self-close complaints. Verifiers compare Before vs. After photos to either close the case (freeing the officer) or flag a **False Claim** for mandatory rework.
- **Multilingual (EN / ಕನ್ನಡ / हिन्दी) + Read Aloud + Offline PWA**: Full UI translation across all 3 languages with Web Speech API Read Aloud and IndexedDB offline complaint queuing.
