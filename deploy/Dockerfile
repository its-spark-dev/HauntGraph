# Minimal container image for the HauntGraph backend (Task 1.6, optional path).
#
# This exists to de-risk the eventual hosted demo (Task 19.1). It is NOT built
# by deploy/smoke.sh unless a working Docker daemon is present. In this
# environment the Docker daemon is unavailable, so the smoke check uses the
# local-uvicorn path instead (see deploy/README.md).
#
# Build:  docker build -f deploy/Dockerfile -t hauntgraph:smoke .
# Run:    docker run --rm -p 8137:8137 hauntgraph:smoke
# Probe:  curl -fsS http://127.0.0.1:8137/health   # -> {"status":"ok"}

FROM python:3.11-slim

WORKDIR /app

# Install the backend package and its runtime dependencies.
COPY backend/ /app/backend/
RUN pip install --no-cache-dir -e /app/backend

EXPOSE 8137

# Simple container-level liveness probe hitting the same endpoint.
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8137/health').status==200 else 1)"

CMD ["python", "-m", "uvicorn", "hauntgraph.api.app:app", "--host", "0.0.0.0", "--port", "8137"]
