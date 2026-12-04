# hiking-catalog

Catalog of hiking trails in Slovenia: search trails by filters. Part of the hiking planner (RSO 2026/27).

Python 3.12, FastAPI, SQLAlchemy + PostgreSQL/PostGIS, Alembic. Clean architecture:
`app/domain` (entities, ports) ← `app/usecases` ← `app/web` (HTTP), with `app/adapters` implementing the ports
(`memory.py` in-memory, `db/` PostgreSQL).

## Run locally

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8001
# http://localhost:8001/docs
```

Without `DATABASE_URL` the service uses 3 in-memory sample trails, so no database is needed.
With `DATABASE_URL` set (env var or `.env`) it uses PostgreSQL; see Database below.

## Configuration

All settings are in `app/config.py` and read from environment variables (or a `.env` file in the repo
root for local runs; real env vars take precedence). Template: `.env.example`.

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | *(unset)* | SQLAlchemy URL of the catalog DB, e.g. `postgresql+psycopg://catalog:catalog@localhost:5432/catalog`. Unset = in-memory sample trails. Also used by Alembic and the seed script. |

## Database

```bash
# 1. PostgreSQL 16 + PostGIS 3.5 in Docker (once; afterwards: docker start catalog-db)
docker run -d --name catalog-db -e POSTGRES_USER=catalog -e POSTGRES_PASSWORD=catalog \
  -e POSTGRES_DB=catalog -p 5432:5432 postgis/postgis:16-3.5

# 2. Config
cp .env.example .env

# 3. Create/update the tables (runs migrations/versions/*)
uv run alembic upgrade head

# 4. Load seed trails (idempotent: safe to run again)
uv run python -m app.adapters.db.seed
```

Changing the schema: edit `app/adapters/db/models.py`, then
`uv run alembic revision --autogenerate -m "<what changed>"`, **read the generated file** in
`migrations/versions/`, and apply it with `uv run alembic upgrade head`.
`uv run alembic check` tells you whether the models and the database still match.

## Run with Docker

The image contains the app, migrations and seed data; the container listens on port 8000.
Configuration comes only from environment variables (`.env` is excluded by `.dockerignore`).

```bash
docker build -t hiking-catalog:dev .

# Uses the catalog-db container from "Database" above. Inside a container "localhost" is the
# container itself, so we reach the laptop's port 5432 via host.docker.internal.
docker run --rm -p 8001:8000 \
  -e DATABASE_URL=postgresql+psycopg://catalog:catalog@host.docker.internal:5432/catalog \
  --add-host=host.docker.internal:host-gateway hiking-catalog:dev
# http://localhost:8001/docs

# Migrations / seed can run from the same image (append to the docker run command above):
#   ... hiking-catalog:dev alembic upgrade head
#   ... hiking-catalog:dev python -m app.adapters.db.seed
```

## Tests

```bash
uv run pytest                      # unit tests; database tests are skipped

# Database (integration) tests: need a separate, throwaway database (they empty the table)
docker exec catalog-db createdb -U catalog catalog_test        # once
TEST_DATABASE_URL=postgresql+psycopg://catalog:catalog@localhost:5432/catalog_test uv run pytest

uv run ruff check . && uv run ruff format .
```

## API

| Method | Path | Description |
|---|---|---|
| GET | `/trails?maxLengthKm=` | Search trails (ordered by name); each trail includes its `startPoint` (`lat`, `lon` in WGS 84) |
| GET | `/health/live` | Liveness probe |
| GET | `/docs`, `/openapi.json` | API documentation |
