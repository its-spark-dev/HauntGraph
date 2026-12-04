# HauntGraph public deployment readiness (Task 19.1, R11)

Scope of this document: **readiness only.** Nothing was deployed, no account was created, no image
was built or pushed. Docker is installed but its daemon is not running on the authoring machine
(`docker info` fails), so the container path is unexercised.

## Decision

**PUBLIC DEPLOYMENT HOLD.**

Not every requirement is MET with evidence. No hosting platform is chosen, no domain or HTTPS
exists, and neither image has been built. The unmet items are listed under
[What the owner must provide](#what-the-owner-must-provide).

## Topology

```
internet --HTTPS--> platform LB / TLS terminator --> nginx edge (deploy/proxy/nginx.conf)
                                                      |  /        static frontend (VITE_API_BASE_URL=/api)
                                                      |  /api/*   allowlisted routes only
                                                      v
                                              uvicorn, ONE worker (deploy/Dockerfile, target api)
                                                      |
                                              /data volume: evidence.sqlite3 (only persistent state)
```

The API container publishes no port. The browser talks to one origin, so production CORS is empty
(`HAUNTGRAPH_CORS_ORIGINS` unset under the public profile means no cross-origin allowance).

### Why exactly one worker

The per-client rate limiter, the concurrent-run slots (2) and the retained-run capacity check are
in-process memory. With N workers each keeps its own copy: the rate limits multiply by N, the
200-run cap can be overshot by concurrent workers, and the run-slot bound becomes 2N. The image
therefore runs `uvicorn --workers 1`, and cross-request limiting is done at the edge. Do not scale
by adding workers or replicas behind a load balancer. Scale up a bigger single instance, or add a
shared limiter first.

## Production guard (`HAUNTGRAPH_DEPLOYMENT=public`)

Implemented in `backend/hauntgraph/api/config.py`; tested in
`backend/tests/test_public_deployment_guard.py`. With the variable unset (or `local`), behaviour is
unchanged. Any other value fails at startup. With `public`, startup prints
`hauntgraph: REFUSING TO START (HAUNTGRAPH_DEPLOYMENT=public): <every problem>` to stderr and raises
`PublicDeploymentRefused`. The process exits, so the container never becomes healthy. It refuses:

| Unsafe setting | Refused because |
|---|---|
| `HAUNTGRAPH_LIMITS=unlimited`, or any limit disabled via `create_app(limits=...)` | removes rate, size, run and storage bounds |
| `HAUNTGRAPH_TEST_HOOKS` set | test-only switch |
| `HAUNTGRAPH_TEST_RUN_GATE_DIR` set | test-only hook that holds run slots open |
| CORS origin that is `*`, non-https, or localhost / 127.x / `::1` / `0.0.0.0` | cross-origin access from local or arbitrary pages |
| `HAUNTGRAPH_GIT_REPO` set (or `git_repo_path=`) | no source repository may be reachable from a public server |
| `HAUNTGRAPH_LOCAL_ARTIFACTS` set to an enabled value | see decision below |
| `HAUNTGRAPH_EVIDENCE_DB` missing or relative | the evidence DB must be an explicit absolute path on the persistent volume |

Decisions:

* **Git proof is not needed.** The public scenario set is buggy/corrected only. Its fix/retest
  comparisons are always `existing_impls_compared` with `fix_evidence_status = unverified`, so no
  repository is read. The app also never accepts a repo path from a request.
* **`HAUNTGRAPH_LOCAL_ARTIFACTS` is CLI-only.** Only `hauntgraph/cli/main.py` reads it (default on).
  The API never reads it and has no artifact route. The guard refuses an explicitly enabled value,
  and the image sets it to `off` so the installed CLI refuses `verify-artifact` as well. An unset value
  is tolerated because it has no effect on the server.

## Hardened image (`deploy/Dockerfile`)

| Property | How |
|---|---|
| Non-root | `USER 10001:10001`, no login shell, no home; nginx image is `nginx-unprivileged` |
| Read-only root FS | `read_only: true` in `deploy/compose.yaml`; writable paths are `/data` (volume) and tmpfs `/tmp`, `/scratch` (`HAUNTGRAPH_REPORTS_ROOT=/scratch/reports`); `PYTHONDONTWRITEBYTECODE=1` |
| No source/config leak | `deploy/Dockerfile.dockerignore` is allowlist-style (`*` then re-include) and also blocks `.git`, `.kiro`, `backend/.hauntgraph-local`, `node_modules`, `.venv`, `*.sqlite*`, `.env*`. The api image receives only `backend/pyproject.toml`, `backend/README.md`, `backend/hauntgraph/` |
| Single worker | `--workers 1` (see above) |
| Profile | `HAUNTGRAPH_DEPLOYMENT=public` baked into the image |
| Healthcheck | `GET /health` for api; `/healthz-edge` for web |
| Frontend | built in a node stage with `VITE_API_BASE_URL=/api`, served by nginx |
| uvicorn | `--no-proxy-headers` (the app reads `X-Forwarded-For` itself, only from `HAUNTGRAPH_TRUSTED_PROXIES`), `--no-server-header`, `--limit-concurrency 64`, `--timeout-keep-alive 5`, `--log-level warning` |

Resource limits (in `deploy/compose.yaml`, applied by `docker compose`): api `cpus: 1.0`,
`mem_limit: 512m` (no swap), `pids_limit: 128`, tmpfs `/tmp` 32m and `/scratch` 64m, all capabilities
dropped, `no-new-privileges`. Web: 0.5 CPU, 128m, 64 pids, tmpfs `/tmp` 16m. Equivalent `docker run`
flags for the api container:

```bash
docker run -d --name hg-api --read-only \
  --cpus 1.0 --memory 512m --memory-swap 512m --pids-limit 128 \
  --tmpfs /tmp:size=32m,mode=1777,noexec,nosuid \
  --tmpfs /scratch:size=64m,uid=10001,gid=10001,mode=0700,noexec,nosuid \
  -v hg-evidence:/data \
  --cap-drop ALL --security-opt no-new-privileges:true \
  -e HAUNTGRAPH_TRUSTED_PROXIES=<proxy-ip> \
  hauntgraph-api:staging
```

**Disk limit for the evidence volume.** Docker named volumes have no portable size cap. The
application bound is the 200-execution cap, so measure the DB size after a full 200-run
fill in staging and size the volume to a multiple of that. Enforce the quota with the platform's
volume size (managed PaaS volumes are sized at creation), or an XFS project quota / fixed-size
loopback filesystem on a self-managed host. Until the measurement exists, the disk bound is not
verified.

## Edge (`deploy/proxy/nginx.conf`)

| Control | Setting |
|---|---|
| Request body | `client_max_body_size 4k` (matches the app's 4096-byte bound) |
| Header size | `large_client_header_buffers 4 4k` |
| Slow clients | `client_header_timeout 5s`, `client_body_timeout 5s`, `send_timeout 10s`, `keepalive_timeout 10s`, `reset_timedout_connection on` |
| Upstream | connect 3s, send 10s, read 15s |
| Per-IP rate | POST 6/min (burst 3), others 60/min (burst 20), 10 concurrent connections; excess gets 429 |
| `X-Forwarded-For` | **set** to `$remote_addr`, never appended, so a client-supplied value is discarded. `deploy/compose.yaml` pins this proxy at `172.28.0.10` and sets `HAUNTGRAPH_TRUSTED_PROXIES=172.28.0.10` |
| Verbs | GET, HEAD, POST only |
| Paths | allowlist of the documented API routes; `/api/docs`, `/api/redoc`, `/api/openapi.json` and anything else under `/api/` return 404 |
| TLS | none in the file. Terminate TLS at the platform or enable the commented TLS block with real certificates. Never expose the plain listener publicly |

If a platform load balancer sits in front of this nginx, enable the commented `set_real_ip_from`
block with the load balancer's address range. Without it every client shares one rate-limit bucket.

## Operator procedures

### Storage monitoring

The store is append-only. It holds at most 200 executions (`max_retained_runs`). When
`retained + in-flight >= 200`, `POST /scenarios/{name}/run` returns **503 `demo_storage_full`**, and
nothing is evicted. Read the count (read-only open, safe while the server runs; the image has no
`sqlite3` CLI, so use Python):

```bash
docker exec hg-api python -c "import sqlite3; c=sqlite3.connect('file:/data/evidence.sqlite3?mode=ro', uri=True); print(c.execute('SELECT COUNT(*) FROM execution').fetchone()[0])"
```

(Compose: `docker compose -f deploy/compose.yaml exec api python -c ...`.) Alert at 160 (80 %) so a
reset can be planned. A missing DB file is normal before the first run (the file is created lazily).
Also watch the volume's free space and the container's memory and restart count.

### Operator-only offline reset

There is **no public reset or delete endpoint** (see route enumeration below). To reset:

1. Stop the stack so nothing writes: `docker compose -f deploy/compose.yaml stop`.
2. Archive, never delete: copy `evidence.sqlite3` and any `evidence.sqlite3-wal` / `-shm`
   from the volume to offline storage with a timestamp, and record its SHA-256.
3. Remove the live files from the volume (or mount a fresh volume), then start the stack. The DB is
   recreated empty on the first run.
4. Check `/api/health`, then run one scenario and confirm the count is 1.

The archived DB stays a valid evidence record. Do not edit it.

### Log hygiene

* The API runs at `--log-level warning` and logs no request bodies or evidence content.
* nginx's access log format records the client IP, time, method, **path only** (`$uri`, no query
  string), status and size. It has no bodies, cookies or headers. Keep the container logs
  (stdout) on the platform's log service with a short retention (7 to 14 days) because they contain
  client IPs.
* No secrets are needed or stored: the demo needs no LLM key, and the images contain no `.env`. Do not
  put secrets in `docker run -e` history or in compose files that are committed.
* Do not enable uvicorn access logging at `--log-level info` in production without reviewing what it
  records.

### Fixture labelling

Every scenario run is tagged `is_fixture=1` in the store. In API responses, `is_fixture` appears on
`ExecutionDetail`, `ExecutionRef` (run result), `FixRetestSide`, `GraphNode`, `ObservationView` and
`TimelineEvent`, and `fixture_notice` ("Laboratory fixture data from the Fault_Lab; not a real-world
observation.") appears on `ExecutionDetail`, `EventsView`, `GraphView`, `VerdictView` and both
fix-retest responses. **Gap:** `RunManifest`, and the `claims`, `findings` and `tool_invocations` lists in
`EvidenceView`, carry neither field, and the run result carries no `fixture_notice`. The UI must label these
views itself. See the checklist.

## Route enumeration (from `backend/openapi.snapshot.json`, 14 operations)

| Method | Path |
|---|---|
| GET, POST | `/contracts` |
| GET | `/contracts/{contract_id}` |
| GET | `/executions/{execution_id}` and `/events`, `/evidence`, `/graph`, `/manifest`, `/verdict` |
| POST | `/fix-retest` |
| GET | `/fix-retest/{fix_retest_id}` |
| GET | `/health`, `/healthz` |
| POST | `/scenarios/{name}/run` |

There is no PUT, PATCH or DELETE. The only POST routes create things:

* `POST /contracts`: stores a contract locally. Under the public limits (`fixture_only`) it answers
  403 `fixture_only`, so client-supplied contracts are rejected (covered by
  `test_public_demo_rejects_client_supplied_contracts`).
* `POST /scenarios/{name}/run`: the server runs a fixed scenario and records the observations with
  server-controlled sources.
* `POST /fix-retest`: stores a comparison of two committed implementations as `unverified`.

No route accepts an Observation, an Execution_Claim, a verdict or a provenance field from a client,
and none updates or deletes. FastAPI also serves `/docs`, `/redoc`, `/openapi.json` (not in the snapshot);
the edge blocks them. Re-run this check whenever `make openapi` changes the snapshot.

## Readiness checklist

| # | Requirement | Status | Evidence / gap |
|---|---|---|---|
| 1 | HTTPS for all external traffic | NEEDS PLATFORM | Needs a domain and a TLS terminator. The nginx file has a commented TLS block and no certificate. |
| 2 | All traffic through the proxy | NEEDS PLATFORM | Compose topology publishes only the proxy (loopback in staging) and keeps the api on an internal network. Not exercised: no daemon. |
| 3 | Edge timeouts, body size, rate limit | NEEDS PLATFORM | Configured in `nginx.conf` (table above). `nginx` is not installed here, so the file was not even syntax-checked. |
| 4 | In-process limiter caveat, single worker | MET | `--workers 1` in `deploy/Dockerfile` CMD; reason documented here and in `limits.py`. Static evidence only (image not built). |
| 5 | CPU, memory, disk, process limits | NEEDS PLATFORM | CPU, memory, pids, tmpfs in `compose.yaml` and the `docker run` flags. Evidence-volume disk quota is not set or measured. |
| 6 | DB, Git and config protection | NOT MET | `.dockerignore`, non-root user, read-only root and no Git repo (guard) are authored and tested where code-level (guard tests). The built image has not been inspected for leaked files. |
| 7 | Storage monitoring | MET | Command and thresholds above. Cap behaviour is tested (`test_storage_cap_refuses_new_runs_without_evicting_evidence`). The read-only Python one-liner was not run against a container. |
| 8 | Operator-only offline reset, no public destructive endpoint | MET | Procedure above. Route enumeration shows no DELETE/PUT/PATCH and no reset route. |
| 9 | No silent eviction | MET | `storage_full` refuses new runs with 503 `demo_storage_full`; the test asserts old evidence is untouched. |
| 10 | Fixture labels on every public response | NOT MET | Partial, see "Fixture labelling". `RunManifest`, `EvidenceView` claims/findings/tool_invocations and the run result's notice are unlabelled. Needs a schema change, which changes the OpenAPI snapshot, so it was not made here. |
| 11 | No endpoint that fabricates trusted evidence, alters provenance or deletes history | MET | 14 operations enumerated; no client path to write an Observation/claim/verdict, and no update/delete. Edge allowlist blocks the extra FastAPI doc routes. |
| 12 | Production refusals (unlimited, test hooks, gate dir, CORS, Git/local artifacts, explicit DB) | MET | 21 tests in `test_public_deployment_guard.py`. |
| 13 | Private staging smoke through the proxy | NOT MET | `deploy/smoke.sh staging` is written but was not run (no Docker daemon). The local-mode smoke (default, public valid, public refused) ran and passed. |

## What the owner must provide

1. **Hosting platform choice and account.** Any host that runs two containers (or one container plus a
   managed edge) with a persistent volume. No platform has been chosen.
2. **Domain and HTTPS.** A DNS name and TLS termination (platform-managed certificate, or certificates
   for the nginx TLS block).
3. **Edge rate limiting.** Either keep the supplied nginx in front, or confirm the platform edge offers
   per-IP limits, request-size and slow-client timeouts equal to those above. Also supply the proxy's
   address for `HAUNTGRAPH_TRUSTED_PROXIES`.
4. **Evidence volume sizing**, after measuring a 200-run DB in staging.
5. **A running Docker daemon** on a staging machine, to build both images and run the staging smoke.
6. **A decision on the fixture-label gap** (item 10): approve a schema change with a snapshot update, or
   accept UI-side labelling for those views.

The hold lifts when items 1 to 13 are all MET with evidence, in particular a recorded private staging
run and an inspection of the built image.

## Submission path and unverified state

Consolidated from the retired SUBMISSION deployment note. Status as of 2026-12-04: no account,
domain, pushed image or paid resource exists, and no secret is stored in this repository.

* **Not executed:** images not built (daemon not running), `nginx.conf` not syntax-checked (no nginx),
  `deploy/compose.yaml` not run, `deploy/smoke.sh staging` not run. The local-mode smoke ran and passed.
* **Application limits** (`backend/hauntgraph/api/limits.py`, implemented and tested): 2 concurrent runs,
  10 writes and 120 reads per minute per client, 4 KiB body, 200-run cap with `503 demo_storage_full`,
  no eviction.
* **Submission path.** The hold is expected to stay in place through the submission. Access is the
  local test build in [`SUBMISSION/judge-testing.md`](../SUBMISSION/judge-testing.md); the GitHub
  repository is the project link and the YouTube video is a recording of the local build, never
  described as a hosted demo. No placeholder or unreachable URL is published.
* **Availability.** The rules put the end of judging at January 29, 2027 (1:00 pm PT). Any future public
  app would have to stay free and available until then. No availability plan exists.
* **If hosting is attempted later:** run the private staging steps below first, never bind staging to
  `0.0.0.0` without edge TLS, never use `HAUNTGRAPH_LIMITS=unlimited` (the guard refuses it), and
  publish a URL only after the staging smoke passes and the URL is reachable while logged out.

## Private local staging (127.0.0.1 only)

Start Docker Desktop (or the daemon), then from the repo root:

```bash
docker info                                              # must succeed
docker compose -f deploy/compose.yaml up --build -d      # publishes ONLY 127.0.0.1:8080
docker compose -f deploy/compose.yaml ps                 # both services should be healthy
deploy/smoke.sh staging                                  # BASE_URL defaults to http://127.0.0.1:8080/api
open http://127.0.0.1:8080/                              # built UI
```

Inspect the image for leaks (should print nothing for the second command, and `haunt` or 10001 for the first):

```bash
docker run --rm --entrypoint id hauntgraph-api:staging
docker run --rm --entrypoint sh hauntgraph-api:staging -c 'find / -xdev \( -name .git -o -name "*.sqlite*" -o -name .kiro \) 2>/dev/null' 
```

(The python:3.11-slim image has `sh`; the second command should list nothing.) Tear down:
`docker compose -f deploy/compose.yaml down` (add `-v` only to drop the staging evidence volume).
Never change `127.0.0.1:8080:8080` to `0.0.0.0` for staging.

No Docker-free substitute covers the edge. The Docker-free check is `deploy/smoke.sh` (local mode).
