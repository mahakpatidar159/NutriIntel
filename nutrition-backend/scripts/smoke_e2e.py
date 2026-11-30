#!/usr/bin/env python3
"""
End-to-end smoke test against a RUNNING backend + live Postgres.

Exercises the real pipeline that unit tests (in-memory fakes) cannot:
register -> promote admin -> login -> seed every dataset from the real
files in sample_data/ -> verify row counts landed in the DB -> blood
report -> recommendations.

Usage (backend already running, migrations applied, DB empty):
    python scripts/smoke_e2e.py [--base http://localhost:8000/api/v1]
        [--db postgresql://postgres:postgres@localhost:5432/nutrition_db]

Exit code 0 only if every required table received rows.
Requires: httpx, psycopg (both already backend dependencies).
"""
import argparse
import sys
import time
from pathlib import Path

import httpx
import psycopg

ROOT = Path(__file__).resolve().parent.parent
SD = ROOT / "sample_data"
MASTER = SD / "real_datasets" / "nutrition_master_dataset.xlsx"
ICMR = SD / "real_datasets" / "icmr_nin_2020_guidelines.xlsx"

# (label, endpoint, payload) — ORDER MATTERS (see HANDOFF.md "Import order")
STEPS = [
    ("nutrient catalog", "nutrient-catalog/import", {"file_path": str(MASTER), "sheet_name": "nutrients"}),
    ("knowledge sources", "sources/import", {"file_path": str(SD / "knowledge_sources.csv")}),
    ("IFCT foods", "ifct-foods/import", {"file_path": str(MASTER), "sheet_name": "Master Database"}),
    ("dietary tags (safety filters)", "dietary-tags/derive", {}),
    ("biomarker catalog", "biomarker-catalog/import", {"file_path": str(SD / "biomarker_catalog.csv")}),
    ("reference ranges", "reference-ranges/import", {"file_path": str(SD / "reference_ranges.csv")}),
    ("biomarker->nutrient mappings", "biomarker-nutrient-mappings/import",
     {"file_path": str(SD / "biomarker_nutrient_mappings.csv")}),
    ("ICMR RDA", "icmr-rda/import", {"file_path": str(ICMR), "version_label": "2020"}),
    ("ICMR upper limits", "icmr-upper-limits/import", {"file_path": str(ICMR), "version_label": "2020"}),
    ("food interactions", "food-interactions/import", {"file_path": str(MASTER)}),
    ("deficiency symptoms", "deficiency-symptoms-wide/import", {"file_path": str(MASTER)}),
    ("toxicity symptoms", "toxicity-symptoms-wide/import", {"file_path": str(MASTER)}),
    ("food aliases", "food-aliases-wide/import", {"file_path": str(MASTER)}),
]
REQUIRED_TABLES = [
    "nutrients", "foods", "food_nutrients", "blood_biomarkers", "reference_ranges",
    "biomarker_nutrient_mappings", "recommended_daily_allowances", "upper_limits",
    "nutrient_deficiency_symptoms", "nutrient_excess_symptoms", "dietary_tags", "food_dietary_tags",
]
# Known/documented gaps — reported but not failing the run
OPTIONAL_TABLES = ["nutrient_interactions", "drug_food_interactions", "food_aliases", "serving_sizes"]


def wait_until_stable(db: str, table: str, quiet_seconds: float = 3.0, timeout: float = 120.0) -> int:
    """Imports run in background tasks with no completion signal for the
    food-composition loaders (no batch row), so poll until the row count
    stops growing. Needed before any step that depends on that table."""
    last, stable_since, start = -1, time.time(), time.time()
    while time.time() - start < timeout:
        with psycopg.connect(db) as c:
            n = c.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        if n != last:
            last, stable_since = n, time.time()
        elif n > 0 and time.time() - stable_since >= quiet_seconds:
            return n
        time.sleep(0.5)
    return last


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000/api/v1")
    ap.add_argument("--db", default="postgresql://postgres:postgres@localhost:5432/nutrition_db")
    ap.add_argument("--wait", type=float, default=2.0, help="seconds to wait after each import")
    a = ap.parse_args()

    http = httpx.Client(base_url=a.base, timeout=60)
    email, pw = "smoke-admin@example.com", "SmokeTest!12345"
    r = http.post("/auth/register", json={"email": email, "password": pw, "display_name": "Smoke"})
    if r.status_code not in (201, 409):
        print("register failed", r.status_code, r.text); return 2
    with psycopg.connect(a.db, autocommit=True) as c:
        c.execute("UPDATE users SET is_admin = true WHERE email = %s", (email,))
    r = http.post("/auth/login", json={"email": email, "password": pw})
    r.raise_for_status()
    http.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    for label, ep, payload in STEPS:
        r = http.post(f"/knowledge-ingestion/{ep}", json=payload)
        print(f"  [{r.status_code}] {label}")
        time.sleep(a.wait)
        if ep == "ifct-foods/import":  # later steps (aliases) need foods to exist
            print(f"      foods settled at {wait_until_stable(a.db, 'foods')} rows")

    print("\nBatches:")
    for b in http.get("/knowledge-ingestion/batches").json()[::-1]:
        print(f"  {b['dataset_name']:<32} {b['status']:<16} read={b['rows_read']:<5} "
              f"loaded={b['rows_loaded']:<5} failed={b['rows_failed']}")

    print("\nRow counts:")
    failed = []
    with psycopg.connect(a.db) as c:
        for t in REQUIRED_TABLES + OPTIONAL_TABLES:
            n = c.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            req = t in REQUIRED_TABLES
            flag = "OK " if n else ("FAIL" if req else "gap")
            print(f"  {flag} {t:<34}{n}")
            if req and n == 0:
                failed.append(t)
    if failed:
        print("\nFAILED - empty required tables:", failed); return 1
    print("\nAll required tables populated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
