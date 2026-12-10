"""Delete login accounts from the Namma Beedhi database.

Stop the server first, then run from the project folder:
    python delete_user.py someone@example.com        # delete ONE account
    python delete_user.py --all                      # delete EVERY account (+ complaints & alerts)

On Windows use:  py -3 delete_user.py ...
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "data", "namma_beedhi.db")
if len(sys.argv) != 2:
    sys.exit(__doc__)
if not os.path.exists(DB):
    sys.exit(f"Database not found: {DB}")

conn = sqlite3.connect(DB)
conn.execute("PRAGMA foreign_keys = ON")
arg = sys.argv[1].strip().lower()

if arg == "--all":
    n = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if input(f"Delete ALL {n} accounts plus all complaints and alerts? Type YES: ").strip() != "YES":
        sys.exit("Cancelled.")
    for t in ("complaint_history", "complaint_upvotes", "complaints", "notifications", "users"):
        conn.execute(f"DELETE FROM {t}")
    conn.execute("DELETE FROM sqlite_sequence")
    conn.commit()
    print("All accounts deleted. Start the server and register the first Admin again "
          "(a new setup code will be shown in the console).")
else:
    row = conn.execute("SELECT id, name, role FROM users WHERE email = ?", (arg,)).fetchone()
    if not row:
        sys.exit(f"No account with email {arg}. Run list_users.py to see accounts.")
    uid, name, role = row
    used = conn.execute(
        "SELECT COUNT(*) FROM complaints WHERE citizen_id=? OR assigned_officer_id=? OR verifier_id=?",
        (uid, uid, uid),
    ).fetchone()[0]
    if used:
        sys.exit(f"Cannot delete {name}: {used} complaint(s) are linked to this account. "
                 "Use --all to wipe everything, or keep the account.")
    if role == "admin":
        left = conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND id != ?", (uid,)).fetchone()[0]
        if left == 0:
            print("Note: this is the only Admin. After deleting it, register a new Admin with the setup code.")
    conn.execute("DELETE FROM notifications WHERE recipient_user_id = ?", (uid,))
    conn.execute("DELETE FROM complaint_upvotes WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    conn.commit()
    print(f"Deleted {role} account: {name} ({arg})")
conn.close()
