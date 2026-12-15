# hiking-catalog

Catalog of hiking trails in Slovenia: search trails by filters. Part of the hiking planner (RSO 2026/27).

Python 3.12, FastAPI, SQLAlchemy + PostgreSQL/PostGIS, Alembic. Clean architecture:
`app/domain` (entities, ports) ← `app/usecases` ← `app/web` (HTTP), with `app/adapters` implementing the ports
(`memory.py` in-memory, `db/` PostgreSQL).

## Shortcuts (Makefile)

The commands in this README also exist as short `make` targets. `make help` lists them all, and
`make -n <target>` prints the real commands without running them.

```bash
make run           # uv run uvicorn ... --port 8001
make check         # the same checks as CI: ruff lint + format check, pytest, helm lint (dev + prod)
make db-start      # local PostGIS container catalog-db (creates it the first time)
make migrate seed  # alembic upgrade head, then the seed trails
make migration MSG="add difficulty column"   # alembic revision --autogenerate
```

## Run locally

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8001
# http://localhost:8001/docs
```

Without `DATABASE_URL` the service uses 3 in-memory sample trails, so no database is needed.
With `DATABASE_URL` set (env var or `.env`) it uses PostgreSQL; see Database below.

## Configuration

All settings are in `app/config.py` (pydantic-settings). Each one can come from four places;
the first one that has it wins:

1. **environment variables** (in Kubernetes the secret `DATABASE_URL` comes from a Secret as an
   environment variable),
2. a **`.env` file** in the repo root (local runs only; template: `.env.example`; never in the image),
3. the **YAML file `/config/app.yaml`**: in Kubernetes the chart's ConfigMap
   (`helm/templates/configmap.yaml`, filled from the `config.*` chart values). Another path
   can be set with `CONFIG_FILE`; a missing file is skipped,
4. the **defaults** below.

Settings are read once at startup. In Kubernetes, `helm upgrade --set config.logLevel=DEBUG`
changes the ConfigMap, and the pods restart by themselves (checksum annotation). Every setting
of every service: `hiking-platform/docs/config-reference.md`.

| Variable (env) | YAML key / chart value | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | none (secret, env only) | *(unset)* | SQLAlchemy URL of the catalog DB, e.g. `postgresql+psycopg://catalog:catalog@localhost:5432/catalog`. Unset = in-memory sample trails. Also used by Alembic and the seed script. |
| `LOG_LEVEL` | `log_level` / `config.logLevel` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. `DEBUG` also logs every search. |
| `FEATURE_TRAIL_IMPORT` | `feature_trail_import` / `config.features.trailImport` | `false` | Feature flag: allow `POST /trails/import` (else `403`). On in dev, off in prod until the gateway checks for an admin login (Phase 3). |
| `CONFIG_FILE` | | `/config/app.yaml` | Where the YAML config file is. |

Feature flags can be read at `GET /config/features` (the UI uses it to hide features).

**Demo (on kind):**

```bash
curl localhost:8001/config/features                       # {"trailImport":true} (dev values)
helm upgrade catalog hiking-catalog/helm -f hiking-catalog/helm/values-dev.yaml \
  --set postgresql.auth.password="$CATALOG_DB_PASSWORD" --set config.features.trailImport=false \
  -n dev --kube-context kind-rso                          # pods restart by themselves
curl localhost:8001/config/features                       # {"trailImport":false} (port-forward again)
```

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
    ├── deployment.yaml     # the pods: initContainers (wait-for-db → migrate → seed), then the app with probes
    ├── configmap.yaml      # non-secret settings as /config/app.yaml (see Configuration)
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

**Probes** (R11) of the app container:

| Probe | Endpoint | Settings | Failing means |
|---|---|---|---|
| startup | `/health/live` | every 2 s, up to 30 times (60 s) | still starting; the other probes wait. Never passing = restart |
| liveness | `/health/live` | every 10 s, 3 failures | the process hangs: restart the container |
| readiness | `/health/ready` | every 5 s, 2 failures, 3 s timeout | no database: the pod gets no traffic (`0/1 Ready`), no restart |

Demo on kind: `kubectl --context kind-rso -n dev scale statefulset catalog-postgresql --replicas=0`
→ within ~10 s the catalog pod shows `0/1` and `/health/ready` answers `503`; `--replicas=1` → `1/1`
again, with 0 restarts. (`kubectl port-forward` talks to the pod directly, so it still reaches an
unready pod; the Service doesn't.)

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

Deployed by the CI/CD pipeline (see CI/CD below) with `values-prod.yaml`; CI sets the image with
`--set image.repository=<acr>.azurecr.io/hiking-catalog --set image.tag=<commit SHA>`.

**Temporary (until Phase 3):** prod also runs the in-cluster PostgreSQL (`postgresql.enabled: true`),
on a small Azure disk. CI passes its password from the GitHub environment secret
`CATALOG_DB_PASSWORD`. In Phase 3 prod switches to Azure Database for PostgreSQL: set
`postgresql.enabled: false`, drop the password from CI, and create the Secret `db-catalog` before
the next deploy:

```bash
kubectl -n prod create secret generic db-catalog \
  --from-literal=DATABASE_URL='postgresql+psycopg://catalog:<password>@<host>:5432/catalog'
```

Check the prod values without a cluster: `helm lint helm -f helm/values-prod.yaml --set postgresql.auth.password=x`
and `helm template catalog helm -f helm/values-prod.yaml --set postgresql.auth.password=x`.

### Chart values

Empty cell = the default is used.

| Value | Default | dev | prod | Description |
|---|---|---|---|---|
| `replicaCount` | `1` | `1` | `2` | Number of pods. |
| `image.repository` | `hiking-catalog` | `hiking-catalog` | set by CI | Image name without the tag. |
| `image.tag` | `dev` | `dev` | set by CI | Image tag (prod: the git commit SHA). |
| `image.pullPolicy` | `IfNotPresent` | `Never` | `IfNotPresent` | `Never`: the image must already be on the node (`kind load`). |
| `resources` | `{}` | | requests `50m` CPU, `128Mi`; limit `256Mi` | CPU/memory of the app container. |
| `postgresql.enabled` | `false` | `true` | `true` (temporary, until Phase 3) | Run PostgreSQL + PostGIS in the cluster. |
| `postgresql.image` | `postgis/postgis:16-3.5` | | | Image of the in-cluster database (also used by `wait-for-db`). |
| `postgresql.auth.password` | none; required when enabled | via `--set` | via `--set` from CI | Password of the DB user `catalog`. Avoid `@ : / ? # %` (it goes into the URL as-is). |
| `postgresql.storage` | `1Gi` | | | Size of the database volume. |
| `database.existingSecret` | `""` | | `db-catalog` (used from Phase 3) | Secret with the key `DATABASE_URL`; used when `postgresql.enabled` is false. |
| `seed.enabled` | `true` | | | Run the `seed` initContainer. |
| `config.logLevel` | `INFO` | `DEBUG` | `INFO` | Log level (ConfigMap, see Configuration). |
| `config.features.trailImport` | `false` | `true` | `false` | Feature flag for `POST /trails/import`. |

## CI/CD

GitHub Actions workflow: `.github/workflows/ci-cd.yml`.

| Event | Jobs |
|---|---|
| pull request, push to `dev` | `test`: `ruff check`, `ruff format --check`, `pytest` (unit tests), `helm lint` with dev and prod values |
| push to `main` (a merged PR `dev` → `main`), or "Run workflow" on `main` | `test`, then `deploy-prod`: build the image, push it to ACR as `hiking-catalog:<commit SHA>`, `helm upgrade --install catalog` into namespace `prod` with `values-prod.yaml` |

The pipeline logs in to Azure with **OIDC**, so no Azure password is stored in GitHub. The managed
identity `hiking-ci` has a federated credential for this repo + the GitHub environment `prod`.
Its roles are `AcrPush` on the registry and `Azure Kubernetes Service Cluster User Role` on the cluster.

| Name | Where | Type | Value |
|---|---|---|---|
| `AZURE_CLIENT_ID` | org | secret | client ID of the managed identity `hiking-ci` |
| `AZURE_TENANT_ID` | org | secret | Azure tenant ID |
| `AZURE_SUBSCRIPTION_ID` | org | secret | Azure subscription ID |
| `ACR_NAME` | org | variable | `rsohikingacr` (images: `rsohikingacr.azurecr.io/hiking-catalog:<sha>`) |
| `AKS_RESOURCE_GROUP` | org | variable | `rso-rg` |
| `AKS_CLUSTER_NAME` | org | variable | `rso-cluster` |
| `CATALOG_DB_PASSWORD` | environment `prod` of this repo | secret | password of the temporary in-cluster prod database (random; until Phase 3) |

The environment `prod` may only be used from the `main` branch. The AKS cluster must be running
(`az aks start -g rso-rg -n rso-cluster`), otherwise the deploy job fails.

What is running and from which commit:

```bash
az aks get-credentials -g rso-rg -n rso-cluster        # once: kubectl context "rso-cluster"
kubectl --context rso-cluster -n prod get pods,svc
helm --kube-context rso-cluster -n prod history catalog    # one revision per deploy
kubectl --context rso-cluster -n prod get deploy catalog -o jsonpath='{.spec.template.spec.containers[0].image}'
```

Rollback, quick: `helm --kube-context rso-cluster -n prod rollback catalog <revision>` (an older
revision = the older image tag and values). Clean: revert the bad commit on `main`, and the pipeline
deploys the result like any other change.

## Tests

```bash
uv run pytest                      # unit tests; database tests are skipped

# Database (integration) tests: need a separate, throwaway database (they empty the table)
docker exec catalog-db createdb -U catalog catalog_test        # once
TEST_DATABASE_URL=postgresql+psycopg://catalog:catalog@localhost:5432/catalog_test uv run pytest

uv run ruff check . && uv run ruff format .
```

## API

Full, interactive documentation: `/docs` (Swagger UI) and `/openapi.json`. `make openapi` writes
the same document to `openapi.json`; CI keeps it as a build artifact of every run (Actions tab ->
the run -> Artifacts -> `openapi`).

| Method | Path | Description |
|---|---|---|
| GET | `/trails` | Search trails, ordered by name. Optional filters (all must match): `region`, `difficulty`, `maxLengthKm`, `maxAscentM`, `maxDurationMin`, and `lat` + `lon` + `radiusKm` together (trails that start within that distance). No track in the results. |
| GET | `/trails/{trail_id}` | One trail with its `track` (list of `{lat, lon}` points). `404` if unknown. |
| GET | `/trails/{trail_id}/geojson` | The same trail as a GeoJSON Feature (`application/geo+json`, coordinates `[lon, lat]`), for map libraries and GIS tools. |
| POST | `/trails/import` | Admin: insert or update trails from a GeoJSON FeatureCollection (same format as `seed/trails.geojson`), by `source` + `sourceId`. All or nothing. `403` unless `FEATURE_TRAIL_IMPORT` is on. |
| GET | `/config/features` | Feature flags, e.g. `{"trailImport": false}`. |
| GET | `/health/live` | Liveness probe: `200` while the process runs. |
| GET | `/health/ready` | Readiness probe: `200` when the database answers `SELECT 1`, else `503`. |
| GET | `/docs`, `/openapi.json` | API documentation. |

JSON field names are camelCase. Every error has the shape `{"code": "...", "message": "..."}`:

| Code | Status | When |
|---|---|---|
| `VALIDATION_ERROR` | 422 | Wrong or missing parameters/body (e.g. `maxLengthKm=0`, `lat` without `radiusKm`) |
| `TRAIL_NOT_FOUND` | 404 | Unknown trail id |
| `INVALID_TRAIL` | 422 | An imported trail breaks a rule (track with fewer than 2 points, the same trail twice) |
| `FEATURE_DISABLED` | 403 | The endpoint's feature flag is off |

```bash
curl "localhost:8001/trails?difficulty=hard&maxDurationMin=400"
curl "localhost:8001/trails?lat=46.05&lon=14.51&radiusKm=30"        # near Ljubljana
curl localhost:8001/trails/<id>/geojson > trail.geojson              # open on geojson.io
curl -X POST localhost:8001/trails/import -H 'content-type: application/json' \
  --data @seed/trails.geojson                                         # needs FEATURE_TRAIL_IMPORT=true
```
