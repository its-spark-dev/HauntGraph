# HauntGraph container images (Task 19.1 readiness; hardened from the Task 1.6 smoke image).
#
# Two build targets, both built from the REPO ROOT as context:
#
#   api  (default)  FastAPI backend, non-root, single worker, HAUNTGRAPH_DEPLOYMENT=public.
#   web             nginx (unprivileged) serving the built frontend and proxying /api/ to the
#                   backend with edge limits (deploy/proxy/nginx.conf).
#
#   docker build -f deploy/Dockerfile --target api -t hauntgraph-api:staging .
#   docker build -f deploy/Dockerfile --target web -t hauntgraph-web:staging .
#
# What is NOT copied into either image (deploy/Dockerfile.dockerignore): .git, .kiro, local
# evidence DBs, *.sqlite*, venvs, node_modules, tests, docs, SUBMISSION, secrets/env files.
# Only backend/pyproject.toml, backend/README.md and backend/hauntgraph/ enter the api image.

# ---------------------------------------------------------------------------
# Frontend build. VITE_API_BASE_URL=/api: the browser calls the SAME origin and nginx maps
# /api/ to the backend, so no cross-origin (CORS) allowance is needed in production.
# ---------------------------------------------------------------------------
FROM node:20-alpine AS frontend-build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV VITE_API_BASE_URL=/api
RUN npm run build

# ---------------------------------------------------------------------------
# web: static frontend + reverse proxy. Runs as the image's non-root `nginx` user.
# ---------------------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:1.27-alpine AS web
COPY deploy/proxy/nginx.conf /etc/nginx/nginx.conf
COPY --from=frontend-build /src/frontend/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD wget -qO- http://127.0.0.1:8080/healthz-edge || exit 1

# ---------------------------------------------------------------------------
# api: the backend (default target, so a plain `docker build` yields the API image).
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HAUNTGRAPH_DEPLOYMENT=public \
    HAUNTGRAPH_EVIDENCE_DB=/data/evidence.sqlite3 \
    HAUNTGRAPH_REPORTS_ROOT=/scratch/reports \
    HAUNTGRAPH_LOCAL_ARTIFACTS=off

# Non-root user with a fixed uid so volume ownership is predictable. No shell, no home.
RUN groupadd --system --gid 10001 haunt \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin haunt \
 && mkdir -p /data /scratch/reports \
 && chown -R haunt:haunt /data /scratch

WORKDIR /app
# Non-editable install of ONLY the package (no tests, no snapshot, no local DBs).
COPY backend/pyproject.toml backend/README.md /app/backend/
COPY backend/hauntgraph /app/backend/hauntgraph
RUN pip install /app/backend && rm -rf /app/backend

USER 10001:10001
# /data  : persistent volume for the evidence DB (the only state that must survive restarts).
# /scratch, /tmp : tmpfs in production (per-run report DBs; safe to lose).
VOLUME ["/data"]
EXPOSE 8137

HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8137/health', timeout=2).status==200 else 1)"

# EXACTLY ONE worker, on purpose. The per-client rate limiter, the concurrent-run slots and the
# retained-run capacity check live in this process's memory. Several workers would each enforce
# their own copy (limits multiplied by N, 200-run cap raced), so scale by NOT scaling: one
# process, and let the edge proxy do the cross-request limiting.
# --no-proxy-headers: the app reads X-Forwarded-For itself, only from HAUNTGRAPH_TRUSTED_PROXIES.
# Binds 0.0.0.0 INSIDE the container network namespace; the host publishes nothing for this
# service (deploy/compose.yaml keeps it on an internal network behind the proxy).
CMD ["python", "-m", "uvicorn", "hauntgraph.api.app:app", \
     "--host", "0.0.0.0", "--port", "8137", "--workers", "1", \
     "--no-proxy-headers", "--no-server-header", \
     "--timeout-keep-alive", "5", "--limit-concurrency", "64", "--log-level", "warning"]
