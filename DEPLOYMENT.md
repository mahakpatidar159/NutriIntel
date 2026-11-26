# Running NutriIntel (backend + frontend)

Two ways to run the stack. Neither has been executed in the environment
this was prepared in (no network access to install FastAPI/SQLAlchemy/
Streamlit/Postgres) — both are configuration written to match the
existing code exactly, not verified end-to-end. Treat first boot as
the real test.

## Option A — Docker Compose (new, added in this pass)

1. Put `nutrition-backend/`, `frontend/`, and this repo's
   `docker-compose.yml` in the same parent directory:

   ```
   some-folder/
     docker-compose.yml
     nutrition-backend/
     frontend/
   ```

2. From `some-folder/`:

   ```bash
   docker compose up --build
   ```

   This starts Postgres, runs `alembic upgrade head` against it, starts
   the FastAPI backend on `:8000`, and starts the Streamlit frontend on
   `:8501`, wired together via `DATABASE_URL` and
   `NUTRITION_API_BASE_URL` — the same environment variables both apps
   already read via their own `config.py`/`Settings`, nothing new.

3. Open http://localhost:8501, register a user, then log in.

4. To reach the **Admin** page, promote that user by hand (per both
   HANDOFF docs, there is no API for this):

   ```bash
   docker compose exec db psql -U postgres -d nutrition_db \
     -c "UPDATE users SET is_admin = true WHERE email = 'you@example.com';"
   ```

   Log out and back in on the frontend afterwards — the JWT was
   issued before the promotion and carries the old `is_admin` claim
   until a fresh login re-issues it.

5. For a real deployment, override `JWT_SECRET_KEY` — either export it
   before `docker compose up` or put it in a `.env` file next to
   `docker-compose.yml`:

   ```
   JWT_SECRET_KEY=<a long random value>
   ```

## Option B — Running each half directly (unchanged from each project's own README)

See `nutrition-backend/README.md` and `frontend/README.md` — this pass
didn't change either app's non-Docker run instructions, only added the
Docker path as an alternative.

## What Docker Compose does NOT solve

- It does not seed any reference data (biomarker catalog, nutrient
  catalog, food composition, ICMR/IFCT datasets, etc.) — that's still
  done through the Admin page's ingestion endpoints (or `POST
  /ingestion/*`/`POST /knowledge-ingestion/*` directly), same as
  without Docker. `./nutrition-backend/sample_data` is mounted into
  the backend container read-only at `/app/sample_data` so those
  file_path fields can reference it without a rebuild.
- It does not change the fact that the ingestion endpoints are
  fire-and-forget background tasks with no status polling — that's a
  documented backend/frontend characteristic, not something compose
  can paper over.
