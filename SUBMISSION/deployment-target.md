# HauntGraph — Deployment Target Skeleton

> **STATUS: SKELETON (task 1.5).** This records the chosen hosting approach and
> reserves config placeholders. **No paid resources are provisioned and no paid
> service is stood up by this task.** This is a docs/skeleton reservation only.

---

## Chosen hosting approach (candidate)

**A single container on a free-tier-capable container PaaS.**

Per the approved design's Public Deployment Strategy, the decision is a small
hosted backend (a container on a PaaS) running **bounded live scenarios** as the
**primary** target, packaging a hosted FastAPI backend plus the React frontend.

Candidate free-tier-capable container PaaS options (choose one at provisioning
time; all have a free or free-trial tier suitable for a bounded demo):

- A container PaaS free tier (e.g. a Render-style / Railway-style / Fly.io-style
  container host) — primary candidate.
- A platform that builds and runs a single container image from the repo with a
  health check and a public URL.

Selection is deferred to the actual deploy task (**task 1.6** early deploy smoke,
and **task 19.1** full backend-connected hosted live demo). This file only
**reserves** the target and records placeholders; it does **not** provision an
account or paid resources.

### Why this target

| Option | Pros | Cons |
|---|---|---|
| Small hosted backend running bounded live scenarios | real live verdict from executed code; strongest "real code" story | needs a running server + cost/ops + resource guards |
| Fully static frontend over prebuilt JSON snapshot | cheapest, no server | no live run; weakest story; fallback only |
| Container on a PaaS | realistic, isolable, easy resource limits | more setup, cold starts |

(Reproduced in summary from the design's Public Deployment Strategy.)

---

## Primary vs fallback

- **PRIMARY target:** the **hosted live demo** — a container on a free-tier
  PaaS that executes a fresh bounded Phantom_Success run and produces a live
  Outcome_Verdict.
- **Fallback:** the **local-build walkthrough video** (recorded) plus the
  offline clean-clone path. The video supplements the working application; it
  does not substitute for it.

The hosted live demo is the PRIMARY target. The local-build video is the
FALLBACK if hosting is unavailable during judging.

---

## Environment / config placeholders (reserve now, fill at provisioning)

These are placeholders only. Do NOT commit real secrets here; secrets belong in
the host's env/secret store, never in the repo.

```env
# --- HauntGraph hosted demo (PLACEHOLDERS — do not fill with real secrets in-repo) ---
HAUNTGRAPH_ENV=TODO_production_or_demo
HAUNTGRAPH_PORT=TODO_PORT                 # port the container listens on
HAUNTGRAPH_PUBLIC_BASE_URL=TODO_PUBLIC_URL  # becomes the Devpost demo URL
HAUNTGRAPH_FRONTEND_ORIGIN=TODO_FRONTEND_ORIGIN

# Public-demo resource bounds (design defaults — confirm before launch)
HAUNTGRAPH_PER_RUN_RUNTIME_CAP_MS=TODO    # design default ~3000ms wall-clock
HAUNTGRAPH_MAX_CONCURRENT_RUNS=TODO       # design default 4
HAUNTGRAPH_PER_IP_RATE_LIMIT=TODO         # design default ~1 run / 10s
HAUNTGRAPH_STORED_RUNS_CAP=TODO           # design default ~200, FIFO eviction
HAUNTGRAPH_SCENARIO_ALLOWLIST=TODO        # fixed scenario set only

# No paid LLM credentials are required for the core demo (R11). Leave unset.
```

Config placeholders to reserve (host side):
- Health-check endpoint path (the deploy smoke in **task 1.6** / `deploy/` will
  exercise this — referenced here, not edited by this task).
- Container build target (Dockerfile / build config lives under `deploy/`,
  owned by task 1.6 — linked here, not created here).
- A public URL to be recorded back into
  [`SUBMISSION/devpost-draft.md`](./devpost-draft.md) once provisioned.

---

## Task 19.1 readiness update

**Status: PUBLIC DEPLOYMENT HOLD.** The platform is still not chosen. Hardened images, an nginx edge
example, a compose reference topology, a production guard
(`HAUNTGRAPH_DEPLOYMENT=public`) and operator procedures are written. See
[`docs/deployment-readiness.md`](../docs/deployment-readiness.md) for the checklist, the
owner's to-do list and the private-staging commands.

The placeholder variables above predate the implementation. The real settings are:

| Placeholder above | Actual |
|---|---|
| `HAUNTGRAPH_ENV` | `HAUNTGRAPH_DEPLOYMENT=public` (refuses unsafe config at startup) |
| `HAUNTGRAPH_MAX_CONCURRENT_RUNS` etc. | fixed in code by the `public_demo` limits: 2 runs at once, 10 writes and 120 reads per minute per client, 4 KiB body |
| `HAUNTGRAPH_STORED_RUNS_CAP` "FIFO eviction" | cap 200, **no eviction**: new runs get 503 `demo_storage_full`; operator-only offline reset |
| `HAUNTGRAPH_FRONTEND_ORIGIN` | not needed: the frontend is same-origin behind the proxy (`HAUNTGRAPH_CORS_ORIGINS` unset) |
| (new) | `HAUNTGRAPH_EVIDENCE_DB` (required, absolute), `HAUNTGRAPH_TRUSTED_PROXIES` |

## Explicit non-provisioning statement

- No account has been provisioned.
- No container has been built or deployed.
- No paid resources have been created.
- No secrets have been stored in this repository.

Provisioning happens in later tasks (1.6 smoke, 19.1 full hosted demo), not in
task 1.5.
