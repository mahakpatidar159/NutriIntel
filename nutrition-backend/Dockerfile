# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

# psycopg[binary] ships its own libpq, so no extra system packages are
# required for the DB driver. gcc/build-essential are only needed if a
# future dependency change forces a source build — kept out for now to
# keep the image small and match "don't add things that aren't needed".
WORKDIR /app

# Install dependencies first (separate layer) so `docker build` only
# re-installs packages when pyproject.toml actually changes, not on
# every source edit.
COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

# Now bring in the actual application code.
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
COPY sample_data ./sample_data

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

EXPOSE 8000

# Runs migrations against whatever DATABASE_URL the container is given,
# then starts the API. `alembic upgrade head` is idempotent — safe to
# run on every container start, including against an already-current
# database (a no-op in that case).
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
