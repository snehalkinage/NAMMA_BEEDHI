"""Set a new password for any account (e.g. a locked-out Admin).

Stop the server first, then run from the project folder:
    python reset_password.py admin@example.com NewPass@123
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from backend.auth import hash_password  # noqa: E402

if len(sys.argv) != 3:
    sys.exit("Usage: python reset_password.py <email> <new_password>")
email, new_pw = sys.argv[1].strip().lower(), sys.argv[2]
if len(new_pw) < 6:
    sys.exit("Password must be at least 6 characters.")

db = os.path.join(HERE, "data", "namma_beedhi.db")
if not os.path.exists(db):
    sys.exit(f"Database not found: {db}")
conn = sqlite3.connect(db)
cur = conn.execute(
    "UPDATE users SET password_hash = ?, approval_status = 'approved' "
    "WHERE email = ? AND approval_status != 'pending'",
    (hash_password(new_pw), email),
)
conn.commit()
if cur.rowcount:
    print(f"Password updated for {email}. Start the server and sign in (this also clears any lockout).")
else:
    print(f"No approved account found with email {email}. Run python list_users.py to see accounts.")
conn.close()
