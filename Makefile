# HauntGraph — clean-clone developer Makefile (Task 1.3)
#
# All targets are robust to being run from the repository root and assume the
# layout: ./backend (Python/FastAPI) and ./frontend (Vite/React/TS).
#
# Supported toolchain:
#   - Python 3.11+  (backend/pyproject.toml declares requires-python >= 3.11)
#   - Node 20 LTS+  (Vite 6 / React 18; developed on Node 26)
#
# The core demonstration runs with NO paid LLM credentials. None of these
# targets make a paid-LLM network call.

# ---- configuration -------------------------------------------------------
ROOT        := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
BACKEND     := $(ROOT)/backend
FRONTEND    := $(ROOT)/frontend
VENV        := $(BACKEND)/.venv
VENV_PY     := $(VENV)/bin/python
VENV_PIP    := $(VENV)/bin/pip
VENV_PYTEST := $(VENV)/bin/pytest

# Prefer an explicit 3.11 interpreter; fall back to python3 / python.
PYTHON ?= $(shell command -v python3.11 2>/dev/null || command -v python3.12 2>/dev/null || command -v python3 2>/dev/null || command -v python 2>/dev/null)

.DEFAULT_GOAL := help
.PHONY: openapi help setup setup-backend setup-frontend test test-backend test-frontend \
        backend-dev frontend-dev e2e demo demo-arc mcp-demo-db clean \
        kiro-repair-before kiro-repair-after kiro-repair-compare \
        ci-preflight-history ci-arc-e2e ci ci-backend ci-frontend ci-gates ci-hygiene ci-no-paid-llm ci-determinism ci-demo-smoke

help: ## Show available targets
	@echo "HauntGraph developer targets:"
	@echo "  make setup         Create backend venv + install deps; npm ci in frontend"
	@echo "  make test          Run backend pytest AND frontend lint + build"
	@echo "  make backend-dev   Run the FastAPI dev server (uvicorn, :8000)"
	@echo "  make frontend-dev  Run the Vite dev server (:5173)"
	@echo "  make e2e           Run the Playwright E2E suite (list until app server exists)"
	@echo "  make demo          Run the Phantom_Success Before/After vertical slice (backend only)"
	@echo "  make demo-arc      Build the three-minute demo arc DB (real repair history; OVERWRITE=1 to replace)"
	@echo "  make mcp-demo-db   Create the local evidence DB for the MCP server demo (OVERWRITE=1 to replace)"
	@echo "  make clean         Remove backend venv and frontend build output"
	@echo "  make ci            Run what CI runs: backend lint+tests, frontend checks, release gates"
	@echo "  make ci-gates      Run all release gates (hygiene, no-paid-LLM, determinism, demo smoke)"
	@echo "  make ci-hygiene | ci-no-paid-llm | ci-determinism | ci-demo-smoke   Run one gate"

# ---- setup ---------------------------------------------------------------
setup: setup-backend setup-frontend ## Install backend + frontend deps (idempotent)
	@echo "==> setup complete"

setup-backend: ## Create the backend virtualenv and install the package (editable, with dev extras)
	@echo "==> backend: using interpreter '$(PYTHON)'"
	@test -n "$(PYTHON)" || { echo "ERROR: no Python interpreter found (need 3.11+)"; exit 1; }
	@test -x "$(VENV_PY)" || { echo "==> backend: creating venv at $(VENV)"; "$(PYTHON)" -m venv "$(VENV)"; }
	@"$(VENV_PY)" --version
	@"$(VENV_PY)" -m pip install --upgrade pip >/dev/null
	@echo "==> backend: pip install -e .[dev]"
	@cd "$(BACKEND)" && "$(VENV_PY)" -m pip install -e ".[dev]"

setup-frontend: ## Install frontend deps reproducibly from the committed lockfile
	@echo "==> frontend: npm ci"
	@cd "$(FRONTEND)" && npm ci

# ---- test ----------------------------------------------------------------
# Run both suites to completion and report a per-suite pass/fail summary even
# if the first suite fails (so one failure never hides the other).
test: ## Run backend pytest AND frontend lint + build; report per-suite result
	@echo "========================================================"
	@echo " HauntGraph test run (backend pytest + frontend lint/build)"
	@echo "========================================================"
	@backend_rc=0; frontend_rc=0; \
	$(MAKE) --no-print-directory test-backend  || backend_rc=$$?; \
	$(MAKE) --no-print-directory test-frontend || frontend_rc=$$?; \
	echo ""; \
	echo "==================== SUITE SUMMARY ====================="; \
	if [ $$backend_rc -eq 0 ];  then echo "  backend  pytest        : PASS"; else echo "  backend  pytest        : FAIL (rc=$$backend_rc)"; fi; \
	if [ $$frontend_rc -eq 0 ]; then echo "  frontend lint + build  : PASS"; else echo "  frontend lint + build  : FAIL (rc=$$frontend_rc)"; fi; \
	echo "========================================================"; \
	[ $$backend_rc -eq 0 ] && [ $$frontend_rc -eq 0 ]

test-backend: ## Run the backend pytest suite
	@echo "---- backend: pytest -q ----"
	@test -x "$(VENV_PYTEST)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@cd "$(BACKEND)" && "$(VENV_PYTEST)" -q

test-frontend: ## Run frontend lint then production build
	@echo "---- frontend: npm run lint ----"
	@cd "$(FRONTEND)" && npm run lint
	@echo "---- frontend: npm run build ----"
	@cd "$(FRONTEND)" && npm run build

# ---- dev servers ---------------------------------------------------------
backend-dev: ## Run the FastAPI backend dev server (uvicorn on :8000)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@cd "$(BACKEND)" && "$(VENV_PY)" -m uvicorn hauntgraph.api.app:app --reload --port 8000

frontend-dev: ## Run the Vite frontend dev server (:5173)
	@cd "$(FRONTEND)" && npm run dev

# ---- end-to-end ----------------------------------------------------------
# Until the application server exists, listing the Playwright tests is an
# acceptable smoke check (per Task 1.2 / 1.3). Override with: make e2e E2E_CMD=...
E2E_CMD ?= npx playwright test --list
e2e: ## Run the Playwright E2E check (lists tests until the app server exists)
	@echo "---- frontend: $(E2E_CMD) ----"
	@cd "$(FRONTEND)" && $(E2E_CMD)

# ---- demo ----------------------------------------------------------------
# Runs the Phantom_Success Before/After vertical slice (laboratory fixture, no LLM,
# no network). The evidence DB is retained under the system temp dir (path printed).
demo: ## Run the Phantom_Success Before/After vertical slice (prints summary; keeps evidence DB)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@cd "$(BACKEND)" && "$(VENV_PY)" -m hauntgraph.orchestration.phantom_success_slice $(DEMO_ARGS)
# ---- MCP demo evidence DB (Task 17.2) --------------------------------------
# Real buggy + corrected runs and one /fix-retest, into a gitignored repo-relative DB.
# Refuses to overwrite; use `make mcp-demo-db OVERWRITE=1` to replace it.
MCP_DEMO_DB ?= $(BACKEND)/.hauntgraph-local/evidence.sqlite3
mcp-demo-db: ## Create backend/.hauntgraph-local/evidence.sqlite3 from real runs (OVERWRITE=1 to replace)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@"$(VENV_PY)" "$(ROOT)/scripts/mcp_demo_db.py" --db "$(MCP_DEMO_DB)" $(if $(OVERWRITE),--overwrite,)
# ---- Kiro repair demonstration (Task 17.2; local only) ------------------------
# Run ONLY with the implementation file committed and clean, so change_reference is recorded.
kiro-repair-before: ## Run kiro_repair_target (phase: before) into the local evidence DB
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@"$(VENV_PY)" "$(ROOT)/scripts/kiro_repair_demo.py" run --phase before
kiro-repair-after: ## Run kiro_repair_target (phase: after) into the local evidence DB
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@"$(VENV_PY)" "$(ROOT)/scripts/kiro_repair_demo.py" run --phase after
DEMO_ARC_DB ?= $(BACKEND)/.hauntgraph-local/demo-arc.sqlite3
demo-arc: ## Build the three-minute demo arc DB from real repair history (needs full git history; OVERWRITE=1 to replace)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@"$(VENV_PY)" "$(ROOT)/scripts/demo_arc.py" --db "$(DEMO_ARC_DB)" $(if $(OVERWRITE),--overwrite,)
kiro-repair-compare: ## POST /fix-retest for BEFORE=<execution id> AFTER=<execution id> (PROVE=1 to request proof)
	@test -n "$(BEFORE)" -a -n "$(AFTER)" || { echo "usage: make kiro-repair-compare BEFORE=exe_... AFTER=exe_..."; exit 1; }
	@"$(VENV_PY)" "$(ROOT)/scripts/kiro_repair_demo.py" compare --before "$(BEFORE)" --after "$(AFTER)" $(if $(PROVE),--prove-fix,)

# ---- OpenAPI contract snapshot (Task 12.2) -------------------------------
openapi: ## Regenerate backend/openapi.snapshot.json from the FastAPI app
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@cd "$(BACKEND)" && "$(VENV_PY)" -m hauntgraph.api.openapi_snapshot
# ---- housekeeping --------------------------------------------------------
clean: ## Remove the backend venv and frontend build output
	@rm -rf "$(VENV)" "$(FRONTEND)/dist"
	@echo "==> cleaned backend venv and frontend/dist"

# ---- CI / release gates (Task 20.1) ---------------------------------------
# Same checks .github/workflows/ci.yml runs. Gate scripts live in scripts/ci/ and use
# only the Python standard library; they run the demo with VENV_PY.
CI_DIR := $(ROOT)/scripts/ci
ci-hygiene: ## Gate: no tracked artefacts, secrets or oversized files
	@$(VENV_PY) "$(CI_DIR)/check_hygiene.py"
ci-no-paid-llm: ## Gate: no paid-LLM deps/imports/hosts; demo makes zero network attempts
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@$(VENV_PY) "$(CI_DIR)/no_paid_llm_gate.py" --python "$(VENV_PY)"
ci-determinism: ## Gate: two fresh demo runs agree on every outcome field (manual + accelerated clock)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@$(VENV_PY) "$(CI_DIR)/determinism_gate.py" --python "$(VENV_PY)"
ci-demo-smoke: ## Gate: demo exits 0, RESULT: PASS, expected Before/After outcomes
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@$(VENV_PY) "$(CI_DIR)/demo_smoke.py" --python "$(VENV_PY)"
ci-gates: ## Run all four release gates to completion and print a summary
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@$(VENV_PY) "$(CI_DIR)/run_all_gates.py" --python "$(VENV_PY)"
ci-backend: ## Backend ruff + black --check + pytest (derandomized; fails on any skip/xfail)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@cd "$(BACKEND)" && "$(VENV)/bin/ruff" check --config pyproject.toml hauntgraph tests ../scripts
	@cd "$(BACKEND)" && "$(VENV)/bin/black" --check --config pyproject.toml hauntgraph tests ../scripts
	@cd "$(BACKEND)" && "$(VENV_PYTEST)" -q -rA --strict-markers --hypothesis-seed=0 -p no:cacheprovider --junitxml="$${TMPDIR:-/tmp}/hauntgraph-junit.xml"
	@$(VENV_PY) "$(CI_DIR)/assert_no_skips.py" "$${TMPDIR:-/tmp}/hauntgraph-junit.xml"
ci-frontend: ## Frontend lint, format:check, tests (if defined), build
	@cd "$(FRONTEND)" && npm run lint && npm run format:check && npm test --if-present && npm run build
ci-preflight-history: ## Fail unless the clone has full history incl. commits 833f198 and 3f6643e
	@python3 "$(CI_DIR)/preflight_history.py"
E2E_FLAGS ?=
ci-arc-e2e: ## Run the full Playwright suite incl. three_minute_arc (needs setup + chromium; fails on flaky)
	@cd "$(FRONTEND)" && npx playwright test --fail-on-flaky-tests $(E2E_FLAGS)
ci: ## Run what CI runs: backend, frontend, then release gates
	@$(MAKE) --no-print-directory ci-backend
	@$(MAKE) --no-print-directory ci-frontend
	@$(MAKE) --no-print-directory ci-gates

# ---- Task 19.3: paced silent screen-capture draft (outside the repo: /tmp/hg-video/<timestamp>/) ----
.PHONY: video-capture
video-capture: ## Record the silent paced demo capture draft (about 4 min; writes to /tmp/hg-video/<timestamp>/)
	@test -x "$(VENV_PY)" || { echo "ERROR: backend venv missing; run 'make setup' first"; exit 1; }
	@cd "$(FRONTEND)" && npx playwright test -c playwright.video.config.ts

# ---- Task 19.3: silent master, narration mux, final check (outputs under gitignored video-out/) ----
MASTER ?= video-out/2026-11-19-silent-master/hauntgraph-demo-silent-master.mp4
.PHONY: video-master video-mux video-check
video-master: ## Build a new silent 1080p30 H.264 master from the latest capture into video-out/ (needs ffmpeg)
	@bash scripts/video/build_master.sh

video-mux: ## Mux owner narration into the master: make video-mux NARRATION=<audio> [MASTER=<mp4>]
	@test -n "$(NARRATION)" || { echo "usage: make video-mux NARRATION=<audio file> [MASTER=<silent master mp4>]"; exit 2; }
	@bash scripts/video/mux_narration.sh "$(NARRATION)" "$(MASTER)"

video-check: ## Validate a final export: make video-check FILE=<mp4>
	@test -n "$(FILE)" || { echo "usage: make video-check FILE=<final mp4>"; exit 2; }
	@bash scripts/video/check_final.sh "$(FILE)"
