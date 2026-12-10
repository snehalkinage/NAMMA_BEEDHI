"""Wipe ALL Namma Beedhi data (accounts, complaints, alerts, photos) so the portal starts empty.

Stop the server first, then run from the project folder:
    python reset_all_data.py
"""
import glob
import os

HERE = os.path.dirname(os.path.abspath(__file__))
for f in glob.glob(os.path.join(HERE, "data", "namma_beedhi.db*")):
    os.remove(f)
    print("Deleted", f)

uploads = os.path.join(HERE, "uploads")
for root, _, files in os.walk(uploads):
    for name in files:
        os.remove(os.path.join(root, name))
print("Cleared uploads. Start the app again with run.bat; register the first Admin to begin.")
