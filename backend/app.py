"""Entry point for Namma Beedhi — Bengaluru Civic Hazard Portal."""

import os
import sys

# Ensure project root is on sys.path when invoked as `python backend/app.py`
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend.server import run_server

if __name__ == "__main__":
    run_server()
