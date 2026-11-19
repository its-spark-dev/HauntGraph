# Deployment smoke check (Task 1.6)

This directory holds the **early deployment smoke check** for HauntGraph. Its
job is narrow: prove, long before the hosted live demo (Task 19.1), that the
built backend can stand up and serve a health endpoint. That de-risks hosting
early instead of discovering deploy problems at submission time.

No paid services, no accounts, and no production infrastructure are introduced
here. The check runs entirely on the local machine.

## What it does

`smoke.sh` performs a local-uvicorn health smoke:

1. Starts the built app (`hauntgraph.api.app:app`) with uvicorn on a local
   port (default `8137`), using `backend/.venv` from Task 1.1 when present.
2. Polls `GET /health` until it answers (or times out).
3. Asserts the response is **HTTP 200** with body **`{"status":"ok"}`**.
4. Shuts the server down and prints `HEALTHY` (exit 0) or `UNHEALTHY`
   (non-zero exit) so it can gate a deploy.

The health route itself lives in `backend/hauntgraph/api/health.py` and is
wired into the app by the factory in `backend/hauntgraph/api/app.py`. Both
`/health` and `/healthz` are served.

## Running it

```bash
# From the repo root:
deploy/smoke.sh

# Override the port if 8137 is busy:
PORT=8200 deploy/smoke.sh

# Point at a specific interpreter:
PYTHON=/path/to/python deploy/smoke.sh
```

Expected tail of a successful run:

```
[smoke] HTTP status: 200
[smoke] body       : {"status":"ok"}
HEALTHY
```

### Make entry point (optional)

Task 1.3 owns the root `Makefile`. This task does not edit it. When that task
adds a target, it can simply delegate to this script:

```make
deploy-smoke:
	deploy/smoke.sh
```

Documenting it here keeps the two tasks from colliding on the Makefile.

## Task 19.1 additions (readiness only, nothing deployed)

* `Dockerfile` now has two targets, `api` (default, non-root, single worker,
  `HAUNTGRAPH_DEPLOYMENT=public`) and `web` (nginx + built frontend). `Dockerfile.dockerignore`
  is an allowlist that keeps `.git`, `.kiro`, local DBs and venvs out of the images.
* `proxy/nginx.conf`: edge limits, `X-Forwarded-For` handling, API path allowlist.
* `compose.yaml`: private staging topology bound to `127.0.0.1:8080`, with CPU, memory, pid and
  tmpfs limits and a read-only root filesystem.
* `smoke.sh` takes a mode: `local` (default; no Docker; also checks the public profile starts and
  refuses unsafe config) or `staging` (against the compose stack; loopback only).

See `docs/deployment-readiness.md` for the checklist and procedures. The section below is the
original Task 1.6 note and is partly superseded by the above.

## Container path (optional, currently blocked)

`Dockerfile` is a minimal image that installs the backend and runs the same
uvicorn app with a container `HEALTHCHECK`. It is provided to smooth the later
hosted demo, but **it is not exercised by `smoke.sh` in this environment**: a
`docker` binary is present but the **Docker daemon is unavailable**
(`docker info` fails), so no image can be built or run here. That is a concrete
environment blocker for the container path only — the local-uvicorn health
smoke above fully satisfies the Task 1.6 minimal check.

When a working Docker daemon is available:

```bash
docker build -f deploy/Dockerfile -t hauntgraph:smoke .
docker run --rm -p 8137:8137 hauntgraph:smoke
curl -fsS http://127.0.0.1:8137/health   # -> {"status":"ok"}
```

## How this extends toward the hosted demo (Task 19.1)

This check is intentionally the thin end of the wedge. The hosted, fully
backend-connected live demo (Task 19.1) builds on it by:

- **Reusing the same health contract** (`/health` → `200 {"status":"ok"}`) as
  the platform liveness/readiness probe, so the hosting target's health check
  needs no new endpoint.
- **Promoting the container path** (`deploy/Dockerfile`) from optional to the
  actual deploy artifact once a host/daemon is available, keeping the local
  smoke as the pre-push gate.
- **Adding readiness, not just liveness**: Task 19.1 can extend the health
  surface to confirm the Evidence_Store is reachable and the built frontend is
  served, while this task stays a dependency-free liveness probe.
- **Serving the built frontend** (Task 1.2 bundle) alongside the API from the
  same deployed app, verified by the same style of scripted smoke.

No paid LLM credentials or paid hosting are required at this stage; the free
deployment target is reserved separately in Task 1.5.
