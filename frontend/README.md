# NutriIntel — Streamlit Frontend

A Streamlit frontend for the existing FastAPI **nutrition-backend**. The backend
is the source of truth: every request body, response field, and endpoint path
used below was read directly from the backend's routers and Pydantic DTOs
(not inferred or guessed). No endpoints or fields were invented.

## Run instructions

```bash
# 1. Start the backend first (separately) — see nutrition-backend's own docs.
#    It must be reachable at http://localhost:8000 by default.

# 2. Install frontend dependencies
cd frontend
pip install -r requirements.txt

# 3. (Optional) point at a non-default backend URL
export NUTRITION_API_BASE_URL="http://localhost:8000/api/v1"

# 4. Run
streamlit run app.py
```

Register a user via the **Home** page, then log in. To reach the **Admin**
page, an operator needs to flip `is_admin=True` on a user row directly in the
database — per the backend's own HANDOFF.md, nothing in the API currently
promotes a user to admin (this is a backend gap, not a frontend omission).

## Architecture

```
frontend/
├── app.py              # Entry point: st.navigation() wiring, admin page conditionally included
├── config.py            # API base URL, palette, constants that mirror backend enums/DTOs exactly
├── pages/                # One file per workflow stage (see mapping below)
├── components/           # theme.py (CSS), sidebar.py, auth_guard.py
├── services/              # One module per backend router group — thin wrappers, 1:1 with endpoints
├── api/
│   └── client.py          # requests wrapper: attaches Bearer token, raises ApiError uniformly
├── utils/
│   ├── session.py          # Session-state schema + pipeline glue (blood report → recs → sizes → plan)
│   └── ui.py                # status/trend badges, formatting, error/empty-state helpers
└── requirements.txt
```

`st.navigation` (not the legacy auto `pages/` sidebar) drives routing, so the
**Admin** page is only added to the navigation list when
`current_user.is_admin` is true — it is genuinely absent from the sidebar for
non-admins, not just blocked after the fact (`components/auth_guard.py`'s
`require_admin_page()` is a defense-in-depth backstop, not the primary gate).

## Endpoint inventory & page mapping

| Page | Backend endpoints used |
|---|---|
| Home | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| Blood Reports | `POST /blood-reports`, `GET /blood-reports/{id}` |
| Recommendations | `POST /recommendations/from-biomarkers`, `POST /recommendations/from-priorities`, `GET /foods` (candidate search), `GET /nutrients` (manual priority picker) |
| Serving Sizes | `POST /serving-sizes/calculate` |
| Meal Planner | `POST /meal-plans`, `GET /meal-plans/{id}`, `GET /meal-plans` |
| Progress | `POST /progress`, `GET /progress/{user_id}/trends` |
| Foods & Nutrients | `GET /foods`, `GET /foods/{id}`, `GET /nutrients`, `GET /nutrients/{id}/profile`, `GET /interactions/nutrients/{id}` |
| Admin (hidden unless `is_admin`) | `GET /ingestion/datasets`, `POST /ingestion/{dataset_name}/import`, `GET /knowledge-ingestion/datasets`, all 14 `POST /knowledge-ingestion/*/import` routes |

Not used directly on a page: `POST /biomarkers/{id}/classify` and
`POST /biomarker-interpretation` have service wrappers
(`services/biomarker_service.py`) but no dedicated page, since
`POST /blood-reports` already returns both classifications and nutrient
signals as part of its normal response — a standalone page would duplicate
that. The wrappers exist for a future "quick re-check without saving a
report" page.

## Authentication

JWT stored in `st.session_state["access_token"]`, attached automatically as
`Authorization: Bearer <token>` by every call through `api/client.py`. The
Admin page is hidden from navigation unless `is_admin=true` on `GET /auth/me`.

**Backend-imposed constraint the frontend has to work around**: auth is only
enforced by the backend on `GET /auth/me` and the two admin ingestion routers
— every other endpoint (blood-reports, recommendations, serving-sizes,
meal-plans, progress) still requires `user_id` explicitly in the request body
or query string rather than deriving it from the bearer token. The frontend
always passes `st.session_state["current_user"]["id"]` through explicitly to
match this.

## Documented API inconsistencies (found during the audit, worked around — not silently papered over)

1. **No biomarker catalog listing endpoint.** `POST /biomarkers/{id}/classify`,
   `POST /progress`, and `POST /recommendations/from-biomarkers` all require a
   `biomarker_id`, but there is no `GET /biomarkers` to browse them. The
   frontend accumulates known biomarker IDs from resolved blood-report entries
   (`utils/session.py: remember_biomarkers_from_entries/classifications`) and
   falls back to manual UUID entry on the Progress page when none are known
   yet.
2. **No "list all foods" or "list categories" endpoint.** `GET /foods`
   requires a 2+ character search query; `GET /foods/category/{id}` requires a
   category UUID that's nowhere listable. Candidate food lists for
   recommendations are built entirely via keyword search + manual add.
3. **Two different "medical conditions" identifier spaces.** The backend's own
   `meal_plans.py` docstring flags this: `UserNutritionContext.medical_conditions`
   (used by Recommendations) is DietaryTag-based, while
   `GenerateMealPlanRequest.medical_conditions` (used by Meal Planner) expects
   MedicalCondition catalog names. The frontend keeps these as two separate
   free-text fields on two separate pages and surfaces a caption explaining
   why, rather than merging them.
4. **Stored meal plans lose explainability on re-fetch.** `GET /meal-plans/{id}`
   intentionally does not return `reasons` / `nutrient_contribution` /
   `household_measure` (per that endpoint's own docstring — recomputing them
   would mean re-running the recommendation pipeline). The "Browse my plans"
   tab shows a plain quantity-in-grams view for stored plans; the full
   explainable view is only available right after generation.
5. **Admin promotion has no API.** Per the backend's own HANDOFF.md, nothing
   in the API ever sets `User.is_admin = True` — an operator must do this by
   hand in the database. The frontend cannot and does not work around this.
6. **Ingestion endpoints are fire-and-forget.** `POST /ingestion/{dataset}/import`
   and every `POST /knowledge-ingestion/*/import` route run the import as a
   FastAPI `BackgroundTask` and immediately return `{"status": "accepted"}` —
   there is no job-status endpoint to poll. The Admin page says this
   explicitly rather than implying a progress bar the API can't back.

## Notes on backend caveats that carry over to the frontend

Per the backend's own HANDOFF.md, most of the backend has been statically
verified (`py_compile`, AST scans) but **never executed against a live
server** — no `pytest` run, no real HTTP request. This frontend was built and
syntax-checked (`python -m py_compile` across all 27 files, clean) against
the backend's actual router/DTO source, but has not been run end-to-end
against a live backend instance either, since none was available in this
environment. Treat the first real run against a live backend + Postgres as
the first genuine integration test of both halves.
