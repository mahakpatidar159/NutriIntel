# Change summary — NutriIntel backend + frontend audit

## Method

Read every backend router (`api/v1/routers/*.py`) against every DTO it
returns/accepts, then read every frontend `services/*.py` wrapper and
every page against those same DTOs — endpoint paths, prefixes, request
bodies vs. query params, response field names. Ran `py_compile` across
both codebases (clean, before and after changes) and a custom AST scan
for the "referenced-but-not-imported" class of bug the backend's own
HANDOFF says was caught once before (0 real hits — two flagged names
were false positives from lambda/`with`-block scoping in my scanner,
confirmed by inspection, not actual bugs).

**Finding: this codebase was already very well synchronized.** Every
endpoint, request field, and response field the frontend uses matches
the backend source exactly — no invented endpoints or fields, no stale
DTO drift. That significantly changes what "improve everything" means
here: there was no large backlog of sync bugs to fix. The changes below
are the real, targeted issues and gaps I found.

## Files modified

### Backend (`nutrition-backend/`)

| File | Change | Why |
|---|---|---|
| `src/app/api/deps.py` | Corrected two stale docstrings on `get_current_user` and `require_admin` that said "not applied anywhere yet" | These were true when Phase 7 was written but became false once Phase 8 actually wired `require_admin` onto both admin routers. Left as-is, a future maintainer reading the dependency's own docstring would wrongly conclude the admin endpoints are unprotected. The code was already correct — only the comment was wrong. |
| `.env.example` | Added `JWT_ALGORITHM` and `PASSWORD_HASH_ITERATIONS` | `core/config.py` defines both as overridable `Settings` fields; the example file silently omitted them, so an operator following `.env.example` wouldn't know these knobs exist. |
| `.gitignore` (new) | Standard Python ignores | None existed; `__pycache__`/`.pyc` files were present in the delivered tree (removed, see below). |
| `Dockerfile` (new) | Multi-stage-free slim image, installs from `pyproject.toml`, runs `alembic upgrade head` then `uvicorn` on container start | No Docker config existed at all. This is additive deployment scaffolding — it does not change any application code, config default, or migration. |
| `.dockerignore` (new) | Excludes dev-only files from the build context | Keeps the image lean; deliberately keeps `sample_data/` in the context since the Admin page's `file_path` fields reference it. |
| Removed `__pycache__/`/`*.pyc` throughout `src/` | Cleanup | These were committed byproducts of a prior Python run in whatever environment built this; they don't belong in the deliverable and `.gitignore` now prevents recurrence. |

### Frontend (`frontend/`)

| File | Change | Why |
|---|---|---|
| `utils/session.py` | Added `set_token()` and `is_token_expired()`; `is_authenticated()` now checks expiry | **Real (if previously inert) bug**: `token_expires_at` was being set to the raw `expires_in` duration (e.g. `3600`), not an actual timestamp — the key name promised an "at" value but held a length of time. Nothing read it before, so it was dead weight rather than a live bug, but it meant client-side expiry detection was impossible even though the field existed to suggest it worked. Now `set_token()` computes a real epoch expiry, and `is_authenticated()`/`require_auth()` actually use it. |
| `pages/home.py` | Login now calls `set_token(token)` instead of manually (and incorrectly) setting `access_token`/`token_expires_at` | Consumes the fix above at its one call site. |
| `components/auth_guard.py` | `require_auth()` now distinguishes "never logged in" from "session expired," and calls `logout()` to clear the stale token before showing the message | Previously a user whose 60-minute token had lapsed would only find out via a bare 401 from whatever action they tried next (login flow improvement, not a redesign — same guard function, same call sites). |
| `.gitignore` (new) | Standard Python/Streamlit ignores | None existed. |
| `Dockerfile` (new) | Slim image, installs `requirements.txt`, runs `streamlit run app.py` bound to `0.0.0.0` | No Docker config existed. Reads `NUTRITION_API_BASE_URL` exactly as `config.py` already does — no new configuration surface invented. |
| `.dockerignore` (new) | Excludes dev-only files | — |

### New top-level files (delivered alongside both zips, not inside either project)

- **`docker-compose.yml`** — Postgres + backend + frontend, wired via the environment variables both apps already read (`DATABASE_URL`, `NUTRITION_API_BASE_URL`). Mounts `nutrition-backend/sample_data` read-only into the backend container so Admin-page ingestion demos work without a rebuild.
- **`DEPLOYMENT.md`** — how to run the compose stack, including the by-hand admin-promotion step (unchanged backend limitation — still no API for it) and an explicit note on what compose does *not* solve (no seed data, no ingestion-status polling).

## Explicitly NOT changed, and why

- **No application logic, recommendation/ranking/scoring code, or database schema changed.** Everything above is docstrings, a config-example gap, a genuinely dead-but-mislabeled session field, dead-code cleanup, and net-new deployment files.
- **No architecture changes.** Same services/repositories/DTOs, same Streamlit page structure, same Clean Architecture boundaries.
- I did **not** touch the two documented backend/frontend "inconsistencies" already called out in both HANDOFF docs (the dual medical-conditions identifier spaces, the missing biomarker/food-catalog listing endpoints) — both are backend API-surface gaps the frontend already works around and explains to the user; fixing them would mean changing backend routes/DTOs, which the brief says not to invent or redesign. They're accurately documented as known limitations, not silently papered over, in both READMEs.

## Remaining runtime risks

- **This backend has never been executed against a live Postgres instance, by anyone, at any point in its history** (confirmed in its own HANDOFF.md, phases 2–8, with one narrow exception: `core/security.py`'s stdlib-only password-hashing/JWT primitives were genuinely executed once, per that HANDOFF entry). Every router, service, and repository beyond that one module is still only statically verified.
- **I could not change that in this pass.** My environment has no network access — `pip install fastapi` (or sqlalchemy, streamlit, pytest, anything) fails with no matching distribution found. I could not install the dependencies, could not run `pytest`, could not start Postgres, and could not exercise a single HTTP request end-to-end.
- The Docker/compose files are therefore **written to match the code, not verified by running them.** The most likely first-boot issues, in rough order of likelihood:
  1. A dependency version conflict inside `pyproject.toml`'s pinned ranges that's never been resolved by an actual `pip install` (every phase of backend HANDOFF flags this as unverified).
  2. An Alembic migration that fails to apply cleanly against a truly empty database (each migration was hand-reviewed, per HANDOFF, but never run).
  3. A FastAPI/Pydantic version-compatibility issue in a response model (e.g. `response_model=list[FoodDTO]` shapes) that only surfaces once real request/response serialization happens.
  4. Streamlit/`st.navigation` API-shape assumptions in `app.py` that depend on the exact Streamlit version pinned by `requirements.txt`'s `>=1.36` floor — untested against any concrete released version in this pass.

## What still requires real execution

1. `docker compose up --build` (or the manual run path in each project's own README) as the actual first integration test of both halves together.
2. `PYTHONPATH=src python -m pytest tests/ -q` in the backend — flagged as the first priority in the backend's own HANDOFF and still not done, here or previously.
3. A manual walk through the full pipeline in the UI (register → login → submit blood report → recommendations → serving sizes → meal planner → progress) against a real backend, which is the only way to find the class of bug static analysis can't (e.g. actual FastAPI validation-error shapes reaching `_extract_detail()` in `api/client.py`, actual Streamlit rendering of the dataframes/plotly charts built from live data).
4. Promoting a user to `is_admin` and exercising the Admin page's ingestion triggers against a live filesystem path, to confirm the background-task-based import actually completes (there's no status endpoint to poll — success can currently only be inferred from checking the database directly afterward).

## Verification status, stated plainly

- **Verified (static):** both codebases are internally consistent, frontend↔backend contracts match exactly, `py_compile` clean, no undefined-name bugs found, all my own edits keep both compiling clean.
- **Not verified (runtime):** nothing has been run. Not by me, and — per the backend's own HANDOFF — not by anyone for the vast majority of this codebase's history. Treat first execution as a real test, not a formality.


## Session 1 (2026-11-13) — runtime audit
See `HANDOFF.md` §7 for the full list. Summary: migration 0007; biomarker catalog importer + endpoint; job runner + `/batches`; `sheet_name` forwarding; ICMR counting fix; unambiguous alias matching; 7 new tests (191 total); `scripts/smoke_e2e.py`.
