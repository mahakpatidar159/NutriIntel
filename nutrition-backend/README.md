# AI-Powered Personalized Nutrition Platform — Backend Foundation

Backend-only foundation for a system that interprets blood biomarkers
against reference ranges and recommends foods/nutrients accordingly.
**No diagnosis logic, no authentication, no frontend, and no
hardcoded or fabricated nutrition data are included** — see
`ARCHITECTURE.md` for the full design rationale.

## Stack
FastAPI · Python 3.12 · PostgreSQL · SQLAlchemy 2.0 · Alembic · Pydantic v2 · uv · Pytest

## Setup

```bash
# Install uv if you don't have it: https://docs.astral.sh/uv/
uv venv
uv pip install -e ".[dev]"

# Configure DB connection
cp .env.example .env   # then edit DATABASE_URL

# Apply schema
uv run alembic upgrade head

# Run the API
uv run uvicorn app.main:app --reload --app-dir src
```

API docs: `http://localhost:8000/docs`

## Running tests

```bash
uv run pytest
```

## Loading reference/food data

No data is bundled or fabricated. Populate the database by running an
ingestion job against real source files:

```bash
curl -X POST "http://localhost:8000/api/v1/ingestion/usda_fdc/import?file_path=/path/to/usda_csv_dir"
```

See `ARCHITECTURE.md` §7–8 for how the ingestion pipeline works and
how to plug in IFCT / WHO / NIH sources.

## Layout

See `ARCHITECTURE.md` §1 for the full annotated folder structure.
