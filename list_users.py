"""Show every account in the Namma Beedhi database, grouped by role.

Run from the project folder (the server can stay running):
    python list_users.py
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "data", "namma_beedhi.db")
if not os.path.exists(DB):
    sys.exit(f"Database not found: {DB}")

conn = sqlite3.connect(DB)
rows = conn.execute(
    "SELECT role, employee_id, name, email, department_id, designation, "
    "approval_status, availability_status, active_task_count, id "
    "FROM users ORDER BY CASE role WHEN 'admin' THEN 1 WHEN 'department' THEN 2 "
    "WHEN 'verifier' THEN 3 ELSE 4 END, id"
).fetchall()

if not rows:
    print("No accounts yet.")
cur = None
for role, emp, name, email, dept, desig, appr, avail, tasks, uid in rows:
    if role != cur:
        cur = role
        print(f"\n=== {role.upper()} ===")
    print(f"  Badge ID : {emp or '-'}   (system user #{uid})")
    print(f"  Name     : {name}  |  {desig}")
    print(f"  Email    : {email}")
    extra = f"  Dept: {dept}  |" if dept else " "
    print(f" {extra} Approval: {appr}" + (f"  |  {avail}, {tasks} active task(s)" if role == 'department' else ""))
    print()
conn.close()
