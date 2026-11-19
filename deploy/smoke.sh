#!/usr/bin/env bash
#
# HauntGraph deployment smoke checks (Task 1.6, extended for Task 19.1 readiness).
#
# Modes (first argument, default "local"):
#
#   local    No Docker needed. Starts uvicorn from backend/.venv on 127.0.0.1 and checks:
#              1. /health answers 200 {"status":"ok"} (profile unset: the original check)
#              2. HAUNTGRAPH_DEPLOYMENT=public starts with a valid config and serves /health
#              3. HAUNTGRAPH_DEPLOYMENT=public REFUSES to start with unsafe config
#   staging  Checks an already-running PRIVATE staging stack (deploy/compose.yaml) through the
#            edge proxy. BASE_URL defaults to http://127.0.0.1:8080/api and MUST be loopback;
#            the script refuses any other host. Checks health, that /docs and /openapi.json
#            are not exposed, the 4 KiB body limit (413), unsupported verb (405), and one live
#            scenario run whose response carries the fixture labelling.
#
# Exits non-zero (printing "UNHEALTHY") on any failure.
#
# Usage:
#   deploy/smoke.sh                  # local
#   PORT=8123 deploy/smoke.sh local
#   deploy/smoke.sh staging          # after: docker compose -f deploy/compose.yaml up --build -d
#   PYTHON=/path/to/python deploy/smoke.sh
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${REPO_ROOT}/backend"
MODE="${1:-local}"
PORT="${PORT:-8137}"
HOST="127.0.0.1"
APP="hauntgraph.api.app:app"

fail() {
  echo "[smoke] $*" >&2
  echo "UNHEALTHY"
  exit 1
}

# ---------------------------------------------------------------------------------------
# staging mode
# ---------------------------------------------------------------------------------------
staging() {
  local base="${BASE_URL:-http://127.0.0.1:8080/api}"
  case "${base}" in
    http://127.0.0.1[:/]*|http://localhost[:/]*|http://\[::1\][:/]*) ;;
    *) fail "refusing BASE_URL=${base}: staging smoke only targets loopback (127.0.0.1)";;
  esac
  echo "[smoke] staging base: ${base}"

  code() { curl -s -o /dev/null -m 10 -w '%{http_code}' "$@"; }

  local body
  body="$(curl -fsS -m 5 "${base}/health")" || fail "GET /health failed"
  [[ "$(printf '%s' "${body}" | tr -d ' ')" == '{"status":"ok"}' ]] || fail "unexpected /health body: ${body}"

  [[ "$(code "${base}/docs")" == "404" ]] || fail "/docs is exposed"
  [[ "$(code "${base}/openapi.json")" == "404" ]] || fail "/openapi.json is exposed"
  [[ "$(code -X PUT "${base}/contracts")" == "405" ]] || fail "PUT not rejected with 405"

  local big
  big="$(head -c 5000 /dev/zero | tr '\0' 'a')"
  [[ "$(code -X POST -H 'Content-Type: application/json' -d "{\"x\":\"${big}\"}" "${base}/contracts")" == "413" ]] \
    || fail "oversized (>4 KiB) body not rejected with 413"

  local run
  run="$(curl -fsS -m 20 -X POST -H 'Content-Type: application/json' \
    -d '{"impl":"buggy","fault":"on","seed":1}' "${base}/scenarios/phantom_success/run")" \
    || fail "scenario run failed"
  printf '%s' "${run}" | grep -q '"is_fixture"[ ]*:[ ]*true' || fail "run response lacks is_fixture=true"
  printf '%s' "${run}" | grep -q 'fixture_notice' || fail "run response lacks fixture_notice"

  echo "[smoke] staging checks passed"
  echo "HEALTHY"
}

if [[ "${MODE}" == "staging" ]]; then
  staging
  exit 0
fi
[[ "${MODE}" == "local" ]] || fail "unknown mode '${MODE}' (use local or staging)"

# ---------------------------------------------------------------------------------------
# local mode
# ---------------------------------------------------------------------------------------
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

SERVER_PID=""
TMP_DIR="$(mktemp -d)"
stop_server() {
  if [[ -n "${SERVER_PID}" ]] && kill -0 "${SERVER_PID}" 2>/dev/null; then
    kill "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
  SERVER_PID=""
}
cleanup() {
  stop_server
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

# start_server [VAR=value ...]  (always bound to loopback)
start_server() {
  (
    cd "${BACKEND_DIR}"
    exec env "$@" "${PY}" -m uvicorn "${APP}" --host "${HOST}" --port "${PORT}" \
      --workers 1 --log-level warning
  ) &
  SERVER_PID=$!
}

check_health() {
  local url="http://${HOST}:${PORT}/health" status="" body=""
  for _ in $(seq 1 30); do
    kill -0 "${SERVER_PID}" 2>/dev/null || fail "server process exited early"
    if body="$(curl -fsS -m 2 -w '\n%{http_code}' "${url}" 2>/dev/null)"; then
      status="${body##*$'\n'}"
      body="${body%$'\n'*}"
      break
    fi
    sleep 0.5
  done
  [[ -n "${status}" ]] || fail "health endpoint never responded"
  echo "[smoke] HTTP status: ${status}  body: ${body}"
  [[ "${status}" == "200" && "$(printf '%s' "${body}" | tr -d ' ')" == '{"status":"ok"}' ]] \
    || fail "unexpected status/body"
}

echo "[smoke] 1/3 default profile"
start_server HAUNTGRAPH_DEPLOYMENT=
check_health
stop_server

echo "[smoke] 2/3 public profile, valid config"
start_server HAUNTGRAPH_DEPLOYMENT=public \
  HAUNTGRAPH_EVIDENCE_DB="${TMP_DIR}/evidence.sqlite3" \
  HAUNTGRAPH_REPORTS_ROOT="${TMP_DIR}/reports"
check_health
stop_server

echo "[smoke] 3/3 public profile must refuse unsafe config"
set +e
(
  cd "${BACKEND_DIR}"
  HAUNTGRAPH_DEPLOYMENT=public HAUNTGRAPH_LIMITS=unlimited \
    "${PY}" -c "import hauntgraph.api.app" 2>"${TMP_DIR}/refusal.txt"
)
rc=$?
set -e
[[ ${rc} -ne 0 ]] || fail "public profile started with HAUNTGRAPH_LIMITS=unlimited"
grep -q "REFUSING TO START" "${TMP_DIR}/refusal.txt" || fail "refusal message missing on stderr"

echo "HEALTHY"
