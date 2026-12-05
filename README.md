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

## Deploy to Kubernetes (Helm)

The Helm chart is in `helm/`: one chart for every environment; the differences are in
`values-dev.yaml` (local kind cluster) and `values-prod.yaml` (AKS).

```
helm/
├── Chart.yaml              # chart name, chart version, app version
├── values.yaml             # every value with its default and a comment
├── values-dev.yaml         # kind: in-cluster PostgreSQL, image from "kind load"
├── values-prod.yaml        # AKS: 2 pods, resources, database URL from an existing Secret
└── templates/
    ├── _helpers.tpl        # shared labels, name of the DB Secret, the DATABASE_URL env variable
    ├── deployment.yaml     # the pods: initContainers (wait-for-db → migrate → seed), then the app
    ├── service.yaml        # ClusterIP Service "catalog", port 8000
    ├── secret.yaml         # only with in-cluster PostgreSQL: password + DATABASE_URL
    ├── postgresql.yaml     # only with in-cluster PostgreSQL: StatefulSet (PostGIS) + Service + volume
    └── NOTES.txt           # printed after install
```

**Where the database comes from** (this decides what the chart renders):

| Setting | Database | Used in |
|---|---|---|
| `postgresql.enabled: true` | PostgreSQL + PostGIS run by the chart (`catalog-postgresql:5432`); the chart creates the Secret `catalog-db` | dev (kind) |
| `database.existingSecret: <name>` | any PostgreSQL; the Secret (key `DATABASE_URL`) is created by us, outside Helm | prod |
| neither | none: in-memory sample trails, no initContainers | quick tests |

With a database, every new pod first runs these initContainers, in order. Each must exit with 0
before the next one starts; if one fails, Kubernetes runs it again and the app does not start.

1. `wait-for-db` (only with in-cluster PostgreSQL): waits until `pg_isready` succeeds; the job of
   `depends_on: condition: service_healthy` in Compose.
2. `migrate`: `alembic upgrade head` (does nothing when the schema is already up to date).
3. `seed` (if `seed.enabled`): upserts `seed/trails.geojson`.

### Local kind cluster

Needs the kind cluster `rso` (see `hiking-platform/README.md` → Local Kubernetes).
The release must be called `catalog`: the Service gets the release name, and other components
(e.g. the UI's nginx) call `http://catalog:8000`.

The password of the in-cluster dev database is not in git. Pass it with `--set` on every
install/upgrade, always the same one (PostgreSQL keeps the password from its first start). If you
forget it, Helm stops with "postgresql.auth.password is required" before changing anything.
Handy: keep it in an environment variable, e.g. the same value as `CATALOG_DB_PASSWORD` in
`hiking-platform/local/.env`.

```bash
export CATALOG_DB_PASSWORD=<password>   # copy the CATALOG_DB_PASSWORD= value from hiking-platform/local/.env

docker build -t hiking-catalog:dev .
kind load docker-image hiking-catalog:dev --name rso    # copy the image into the kind node

helm lint helm -f helm/values-dev.yaml --set postgresql.auth.password=x
helm template catalog helm -f helm/values-dev.yaml --set postgresql.auth.password=x  # print the YAML
helm upgrade --install catalog helm -f helm/values-dev.yaml \
  --set postgresql.auth.password="$CATALOG_DB_PASSWORD" \
  -n dev --create-namespace --kube-context kind-rso     # install, or upgrade if already installed

kubectl --context kind-rso -n dev get pods -w   # Init:0/3 → Init:1/3 → Init:2/3 → Running 1/1; Ctrl+C
kubectl --context kind-rso -n dev port-forward svc/catalog 8001:8000
# http://localhost:8001/docs
```

The first install takes a few minutes, because the kind node downloads the PostGIS image (once).

After a code change: `docker build` + `kind load` again, then
`kubectl --context kind-rso -n dev rollout restart deploy/catalog`. The tag stays `dev`, so the
rendered YAML doesn't change, and `helm upgrade` alone would not replace the running pods.

```bash
kubectl --context kind-rso -n dev logs deploy/catalog -c migrate   # an initContainer's output (or -c wait-for-db / seed)
kubectl --context kind-rso -n dev exec -it catalog-postgresql-0 -- psql -U catalog -d catalog   # SQL shell
helm --kube-context kind-rso -n dev list                 # installed releases
helm --kube-context kind-rso -n dev history catalog      # revisions (every upgrade adds one)
helm --kube-context kind-rso -n dev uninstall catalog    # remove what the chart created (not the DB volume)
```

`helm uninstall` keeps the database volume (PVC `data-catalog-postgresql-0`), so a reinstall finds
the data again. Fresh start, which deletes the data (also the fix for "password authentication
failed" after using a different password): uninstall, then
`kubectl --context kind-rso -n dev delete pvc data-catalog-postgresql-0`, then install again.

### Production (AKS)

Deployed by the CI/CD pipeline (step 1.8) with `values-prod.yaml`; CI sets the image with
`--set image.repository=<acr>.azurecr.io/hiking-catalog --set image.tag=<commit SHA>`.
The database Secret must exist in the namespace before the first deploy:

```bash
kubectl -n prod create secret generic db-catalog \
  --from-literal=DATABASE_URL='postgresql+psycopg://catalog:<password>@<host>:5432/catalog'
```

Check the prod values without a cluster: `helm lint helm -f helm/values-prod.yaml` and
`helm template catalog helm -f helm/values-prod.yaml`.

### Chart values

Empty cell = the default is used.

| Value | Default | dev | prod | Description |
|---|---|---|---|---|
| `replicaCount` | `1` | `1` | `2` | Number of pods. |
| `image.repository` | `hiking-catalog` | `hiking-catalog` | set by CI | Image name without the tag. |
| `image.tag` | `dev` | `dev` | set by CI | Image tag (prod: the git commit SHA). |
| `image.pullPolicy` | `IfNotPresent` | `Never` | `IfNotPresent` | `Never`: the image must already be on the node (`kind load`). |
| `resources` | `{}` | | requests `50m` CPU, `128Mi`; limit `256Mi` | CPU/memory of the app container. |
| `postgresql.enabled` | `false` | `true` | `false` | Run PostgreSQL + PostGIS in the cluster (dev only). |
| `postgresql.image` | `postgis/postgis:16-3.5` | | | Image of the in-cluster database (also used by `wait-for-db`). |
| `postgresql.auth.password` | none; required when enabled | via `--set` | | Password of the DB user `catalog`. Avoid `@ : / ? # %` (it goes into the URL as-is). |
| `postgresql.storage` | `1Gi` | | | Size of the database volume. |
| `database.existingSecret` | `""` | | `db-catalog` | Secret with the key `DATABASE_URL`; used when `postgresql.enabled` is false. |
| `seed.enabled` | `true` | | | Run the `seed` initContainer. |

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
