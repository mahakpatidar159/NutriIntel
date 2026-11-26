# Personalised Nutrition — Living Handoff

> **Maintenance rule:** update this file at the end of every working session — status table, open issues, and a new entry in the Session Log. It supersedes `nutrition-backend/HANDOFF.md` (the original phase-by-phase build log, which is still accurate about architecture but says "no frontend, ever" and predates the runtime audit).
> Last updated: **2026-11-13 (session 1 — runtime audit)**

---

## 1. What this is
Evidence-based personalised-nutrition platform. FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL backend (`nutrition-backend/`, layered: `api → services → domain ← infrastructure`), plus a `frontend/`. Blood-biomarker values → nutrient signals → ranked foods from IFCT/ICMR-NIN data, with an ingestion layer that loads the scientific datasets in `nutrition-backend/sample_data/`.

## 2. How to run and verify (the part that was never done before session 1)
```bash
cd nutrition-backend
pip install -e .                         # or the deps in pyproject.toml
export DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/nutrition_db
export PYTHONPATH=src
alembic upgrade head                      # 7 migrations, head = 0007
pytest tests -q                           # 191 tests, all green; they use in-memory fakes only
uvicorn app.main:app --port 8000
python scripts/smoke_e2e.py               # REAL end-to-end: seeds every dataset via the API into an EMPTY db and asserts row counts
```
- Admin endpoints need `users.is_admin = true`; there is **no API to promote a user** — set it in SQL (the smoke script does).
- `smoke_e2e.py` must run against an **empty** DB. Re-running imports duplicates rows (see Issue #1).
- Unit tests passing ≠ backend working: before session 1, 170/184 passed while 9 of 12 datasets loaded 0 rows.

## 3. Dataset import order (dependencies are real)
1. `nutrient-catalog/import` (xlsx sheet `nutrients`)
2. `sources/import` (`knowledge_sources.csv`) — registers dataset+version provenance
3. `ifct-foods/import` (sheet `Master Database`) — **takes several seconds**
4. `biomarker-catalog/import` (`biomarker_catalog.csv`) — **new**; prerequisite for 5, 6 and blood reports
5. `reference-ranges/import`, `biomarker-nutrient-mappings/import`
6. `icmr-rda/import`, `icmr-upper-limits/import` (pass `version_label: "2020"` to link the registered source)
7. `food-interactions`, `deficiency-symptoms-wide`, `toxicity-symptoms-wide`
8. `food-aliases-wide/import` — **needs foods fully loaded first**

All imports are fire-and-forget background tasks that return `"accepted"` immediately. IFCT/nutrient-catalog write no batch row, so there is no completion signal: poll the table count (the smoke script does). Outcome of the other imports: `GET /api/v1/knowledge-ingestion/batches` and the `app.ingestion` log.

## 4. Verified status (live Postgres 16, real xlsx files, single clean run)

| Area | Status | Evidence |
|---|---|---|
| Migrations 0001→0007 on empty DB | ✅ | applied; 0007 downgrade/upgrade round-trips |
| Auth (register/login/JWT/admin gate) | ✅ | exercised through live API |
| Nutrient catalog / IFCT foods / food_nutrients | ✅ 30 / 528 / 12,741 | |
| Biomarker catalog / ranges / mappings | ✅ 3 / 5 / 3 | **sample data only — see Issue #2** |
| ICMR RDA | ✅ 328 rows, 0 failed | |
| ICMR upper limits | ⚠️ 130 loaded, 6 refused | 6 are range values like `600-800`; refused by design (never guess) |
| Deficiency / toxicity symptoms | ✅ 72 / 24 | |
| Food interactions | ✅ 11 nutrient + 1 drug interaction | |
| Food aliases | ⚠️ 55 loaded from 13 of 31 foods | 14 ambiguous + 4 unmatched, reported as failures (Issue #5) |
| Serving sizes | ❌ not loaded / not exercised | Issue #4 |
| Blood biomarker → classify → ranked foods | ✅ | Ferritin 8 ng/mL female 30 → `severely_low` → lentils/Bengal gram/bajra ranked from IFCT iron |
| Frontend ↔ backend | ❓ **not tested** | never run in session 1 |
| Docker / DEPLOYMENT.md | ❓ not tested | |

## 5. Open issues (priority order)
1. **P1 — Imports are not idempotent.** Re-running RDA, UL, reference ranges, symptoms, interactions doubles the rows (observed: RDA 656 rows for 328 distinct keys). No natural-key unique constraints exist on those tables (only PKs). Fix: migration 0008 de-duping + unique constraints on natural keys, and `ON CONFLICT DO NOTHING`/lookup-before-insert in the repositories. Decide update-vs-skip semantics first.
2. **P1 — No real biomarker data.** None of the real xlsx files contain biomarkers or reference ranges. `reference_ranges.csv` is labelled "illustrative placeholders, not verified clinical data" in `sample_data/README.md`. Recommendations are not clinically meaningful until sourced ranges are loaded. Needs a real dataset (e.g. lab/NIN reference intervals) — do not invent values.
3. **P1 — Credentials in the repo.** `nutrition-backend/.env` contains what looks like a real DB password. Rotate it, keep `.env` out of version control/zips, ship `.env.example` only. Also change `JWT_SECRET` defaults before any deployment.
4. **P2 — Serving sizes.** `serving-sizes/import` uses the CSV reader (would be fed an xlsx), and the real sheet has free-text weights (e.g. "150 g cooked (~50 g raw)"). Needs an xlsx-aware importer plus a decision on parsing free text. Not exercised this session.
5. **P2 — Alias ambiguity.** "Brinjal" → 22 IFCT varieties, "Coconut", "Bengal gram" etc. A group-level alias model (alias → food group) or a curated mapping file is a product decision. Unmatched: Ivy gourd, Groundnut, Curd, Paneer (not IFCT foods at all). Importer deliberately never picks one of several.
6. **P2 — Fire-and-forget imports.** No completion signal for IFCT/nutrient catalog; order is the caller's responsibility. Consider a job table or synchronous admin mode.
7. **P2 — FastAPI version sensitivity (unverified).** Imports write through the *request-scoped* session in a `BackgroundTask`. It commits correctly on FastAPI 0.162.5 (tested). `pyproject.toml` allows `fastapi>=0.115`; yield-dependency exit timing changed across 0.10x–0.11x, so on older versions this may silently lose data. Pin a tested floor or give jobs their own session.
8. **P3 —** 7 of 9 tracked importers run "unsourced" (warning only) unless the source is registered with a matching `version_label`; only ICMR RDA/UL rows were added to `knowledge_sources.csv`. Two DB indexes (`ix_blood_report_entries_blood_report_id`, `ix_blood_reports_user_id`) exist in migrations but not in the models. No CI. The ICMR source rows added in session 1 derive publisher/version from the filename only — verify.

## 6. Architecture notes that bit us
- `DATASET_NAME` (models/knowledge_registry.py) is the single source of truth; the PG enum, ORM column and `KnowledgeSourceRow` validator derive from it. **Adding a name needs an Alembic migration** (`ALTER TYPE dataset_name ADD VALUE`, inside `autocommit_block`).
- `knowledge_import_batches.knowledge_source_id` is nullable (0007); `dataset_name` identifies unsourced batches.
- Importers count only cells that exist and hold data: absent columns and `-` ("not established") are neither extracted nor failed.
- Test fakes subclass the repository ABCs; adding an abstract method means updating every fake.
- Project rule: **never fabricate nutrition/clinical data**; fail explicitly rather than guess (kept in the alias importer).

## 7. Session log

### Session 1 — 2026-11-13 — runtime audit
Ran the backend for the first time against live Postgres 16 with the real datasets. Baseline: 170/184 tests passing; only nutrients/foods/food_nutrients loaded; API reported "accepted" for imports that all crashed.

**Root causes found and fixed**
- PG enum `dataset_name` lacked `recommended_daily_allowances`, `upper_limits` → ICMR imports crashed. *(migration 0007)*
- `knowledge_import_batches.knowledge_source_id` NOT NULL vs importers passing `None` → 7 importers crashed. *(0007: nullable + `dataset_name`)*
- Nothing could create a `BloodBiomarker` → new `BiomarkerCatalogImporter`, `POST /knowledge-ingestion/biomarker-catalog/import`, `BiomarkerRepository.add`, `sample_data/biomarker_catalog.csv` (3 rows, names/units taken from the existing `reference_ranges.csv`).
- `sheet_name` accepted by 6 endpoints but never forwarded → fixed (`_sheet_kwargs`).
- Background failures invisible → `infrastructure/ingestion/job_runner.py` (logs outcome, re-raises crashes) and `GET /knowledge-ingestion/batches`.
- ICMR importers counted absent columns / `-` cells as failed rows → fixed.
- Alias importer: exact match only → now also accepts a *single unambiguous* whole-word prefix match; ambiguity stays an explicit failure.
- `DATASET_NAME` was duplicated in two files → single definition.

**Tests:** 184 → 191, all green. Fixed 14 failing tests (all test-side: fakes not mirroring column defaults / `category`, generator not iterated, new ABC methods); added tests for the catalog importer, job runner and alias resolution.

**Added:** `scripts/smoke_e2e.py`, migration `0007`, this file.

**Not done / not verified:** Issues #1–#8 above; frontend; Docker; serving sizes; older-FastAPI behaviour.

**Suggested next session:** (1) rotate credentials; (2) fix idempotency (#1) — it affects every re-import; (3) test the frontend against the live backend; (4) decide alias-group and serving-size approaches; (5) source real biomarker reference ranges.
