#!/usr/bin/env bash
#
# Early deployment health smoke check (Task 1.6).
#
# Stands up the built HauntGraph backend with uvicorn on a local port, waits
# for it to come up, curls the health endpoint, asserts HTTP 200 with the
# expected {"status":"ok"} body, then shuts the server down. Exits non-zero
# (and prints "UNHEALTHY") on any failure so it can gate a deploy.
#
# This is the minimal, self-contained check described in the spec. A container
# build (deploy/Dockerfile) is an optional extension that only runs when a
# working Docker daemon is available; see deploy/README.md.
#
# Usage:
#   deploy/smoke.sh                 # auto-detect backend/.venv python
#   PORT=8123 deploy/smoke.sh       # override the port
#   PYTHON=/path/to/python deploy/smoke.sh
#
set -euo pipefail

# Resolve repo layout relative to this script so it works from any CWD.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${REPO_ROOT}/backend"

PORT="${PORT:-8137}"
HOST="127.0.0.1"
APP="hauntgraph.api.app:app"

# Prefer an explicit PYTHON, then the Task 1.1 venv, then PATH python3.
if [[ -n "${PYTHON:-}" ]]; then
  PY="${PYTHON}"
elif [[ -x "${BACKEND_DIR}/.venv/bin/python" ]]; then
  PY="${BACKEND_DIR}/.venv/bin/python"
else
  PY="$(command -v python3)"
fi

echo "[smoke] repo root : ${REPO_ROOT}"
echo "[smoke] python    : ${PY}"
echo "[smoke] app       : ${APP}"
echo "[smoke] endpoint  : http://${HOST}:${PORT}/health"

SERVER_PID=""
cleanup() {
  if [[ -n "${SERVER_PID}" ]] && kill -0 "${SERVER_PID}" 2>/dev/null; then
    echo "[smoke] stopping uvicorn (pid ${SERVER_PID})"
    kill "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

# Launch uvicorn from the backend dir so the package is importable.
echo "[smoke] starting uvicorn..."
(
  cd "${BACKEND_DIR}"
  exec "${PY}" -m uvicorn "${APP}" --host "${HOST}" --port "${PORT}" --log-level warning
) &
SERVER_PID=$!

# Poll until the endpoint answers or we time out.
HEALTH_URL="http://${HOST}:${PORT}/health"
MAX_ATTEMPTS=30
STATUS=""
BODY=""
for attempt in $(seq 1 "${MAX_ATTEMPTS}"); do
  if ! kill -0 "${SERVER_PID}" 2>/dev/null; then
    echo "[smoke] server process exited early" >&2
    echo "UNHEALTHY"
    exit 1
  fi
  if BODY="$(curl -fsS -m 2 -w '\n%{http_code}' "${HEALTH_URL}" 2>/dev/null)"; then
    STATUS="${BODY##*$'\n'}"
    BODY="${BODY%$'\n'*}"
    break
  fi
  sleep 0.5
done

if [[ -z "${STATUS}" ]]; then
  echo "[smoke] health endpoint never responded after ${MAX_ATTEMPTS} attempts" >&2
  echo "UNHEALTHY"
  exit 1
fi

echo "[smoke] HTTP status: ${STATUS}"
echo "[smoke] body       : ${BODY}"

# Assert HTTP 200 and an "ok" status body (tolerant of whitespace).
NORMALIZED_BODY="$(printf '%s' "${BODY}" | tr -d ' ')"
if [[ "${STATUS}" == "200" && "${NORMALIZED_BODY}" == '{"status":"ok"}' ]]; then
  echo "HEALTHY"
  exit 0
fi

echo "[smoke] unexpected status/body" >&2
echo "UNHEALTHY"
exit 1
