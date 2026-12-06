"""Export JSON Schemas of the shared contracts for the frontend.

Run from backend/:  python ../scripts/export_schemas.py
"""

from __future__ import annotations

from pathlib import Path

from loan_wizard.contracts import write_all

OUT_DIR = Path(__file__).resolve().parent.parent / "shared" / "schemas"

if __name__ == "__main__":
    print(f"wrote {write_all(OUT_DIR)} schemas to {OUT_DIR}")
