"""Change the login email of an existing account (e.g. your Admin).

Stop the server first, then run from the project folder:
    python change_email.py old@example.com new@example.com
"""
import os
import sqlite3
import sys

if len(sys.argv) != 3:
    sys.exit("Usage: python change_email.py <old_email> <new_email>")
old, new = sys.argv[1].strip().lower(), sys.argv[2].strip().lower()
if "@" not in new:
    sys.exit("New email is not valid.")

db = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "namma_beedhi.db")
if not os.path.exists(db):
    sys.exit(f"Database not found: {db}")
conn = sqlite3.connect(db)
if conn.execute("SELECT 1 FROM users WHERE email = ?", (new,)).fetchone():
    sys.exit(f"{new} is already used by another account.")
cur = conn.execute("UPDATE users SET email = ? WHERE email = ?", (new, old))
conn.commit()
print(f"Email changed: {old} -> {new}" if cur.rowcount else f"No account found with email {old}. Run python list_users.py.")
conn.close()
