# HauntGraph: deployment target and status

> **STATUS: PUBLIC DEPLOYMENT HOLD (as of 2026-12-04).** No public deployment exists. Nothing has been
> provisioned, built into a pushed image, or deployed. No account, domain or paid resource exists.
> No secret is stored in this repository. The submission is prepared on the **local test build path**
> (see "Satisfiability" below).

## What is prepared (authored, not executed in production)

Details and the full 13-item checklist are in [`docs/deployment-readiness.md`](../docs/deployment-readiness.md).

| Item | Where | State |
|---|---|---|
| Hardened images (non-root, read-only root FS, single worker, allowlist `.dockerignore`) | `deploy/Dockerfile`, `deploy/Dockerfile.dockerignore` | authored; images **not built** (Docker daemon was not running when written) |
| nginx edge (4 KiB bodies, timeouts, per-IP rates, route allowlist, `X-Forwarded-For` reset) | `deploy/proxy/nginx.conf` | authored; **not syntax-checked** (no nginx installed) |
| Compose reference topology with resource limits, private staging on `127.0.0.1:8080` | `deploy/compose.yaml` | authored; **not run** |
| Production guard `HAUNTGRAPH_DEPLOYMENT=public` (refuses unsafe config at startup) | `backend/hauntgraph/api/config.py`, `backend/tests/test_public_deployment_guard.py` | implemented and unit-tested |
| Public-demo limits (2 concurrent runs, 10 writes and 120 reads per minute per client, 4 KiB body, 200-run cap with `503 demo_storage_full`, no eviction) | `backend/hauntgraph/api/limits.py` | implemented and tested |
| Smoke script | `deploy/smoke.sh` | local-mode smoke ran and passed when written; `staging` mode **not run** |
| Operator procedures (storage monitoring, offline reset, log hygiene) | `docs/deployment-readiness.md` | written |

## What is missing

1. A hosting platform choice and account (none chosen; any host that runs two containers or one
   container plus a managed edge, with a persistent volume).
2. A domain and HTTPS termination.
3. A running Docker daemon on a staging machine, then a recorded private staging smoke
   (`deploy/smoke.sh staging`) and an inspection of the built image for leaked files.
4. Edge per-IP rate limiting confirmed (the supplied nginx, or an equivalent) and the proxy address for
   `HAUNTGRAPH_TRUSTED_PROXIES`.
5. Evidence-volume size measured from a 200-run database.
6. A decision on the fixture-label gap (checklist item 10): some public responses (`RunManifest`, and the
   claims, findings and tool invocations of `EvidenceView`) carry no fixture field, so the UI must
   label them, or the schema changes.
7. A plan to keep any public app free and available through the judging period, which the rules say ends
   January 29, 2027 (1:00 pm PT). Task 20.4's availability plan is not done.

The hold lifts only when all 13 checklist items are MET with evidence. At this point it is realistic to
assume **no public URL will exist before the Dec 4 14:00 PT deadline**, and the submission must not
depend on one.

## Satisfiability (what to submit if hosting slips, which is the expected case)

The rules ask for access to a working project through a website, a functioning demo or a test build
(paraphrased from the [Official Rules, "Testing"](https://kiroween.devpost.com/rules)). Judges are not
required to test and may judge from the text and video.

- **Working-app field:** a public URL cannot be provided. Put the **GitHub repository URL** there
  and state in the testing-instructions field that access is a **local test build**; paste
  [`judge-testing.md`](./judge-testing.md) into that field. Do not enter a placeholder or unreachable
  URL.
- **Video:** the YouTube video is a recording of the local build. It supplements the test build and
  is never described as the working application or as a hosted demo.
- The repository must be public with a visible MIT license and a tracked `/.kiro` directory (checked in
  [`docs/submission-readiness.md`](../docs/submission-readiness.md)).

If a public URL becomes available after submission, the owner may add it to the Devpost project
portfolio, but the rules do not allow changes to the submission after the deadline except limited
corrections the organizers permit. Do not plan on it.

## If hosting is attempted anyway (not recommended before the deadline)

Follow the private staging steps in `docs/deployment-readiness.md` first. Never change the staging bind
`127.0.0.1:8080:8080` to `0.0.0.0` without edge TLS, and never deploy with `HAUNTGRAPH_LIMITS=unlimited`;
the production guard refuses it. Record the real URL in `devpost-draft.md` only after the staging
smoke passes and the URL is reachable while logged out.

## Explicit non-provisioning statement

- No account has been provisioned.
- No container has been deployed.
- No paid resources have been created.
- No secrets have been stored in this repository.
