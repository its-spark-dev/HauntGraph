# HauntGraph Backend

The Python/FastAPI/Pydantic/SQLite backend for HauntGraph, an evidence-driven
outcome verification product for AI agents and automated workflows.

This directory currently holds the project skeleton (Task 1.1): the package
layout, dependency configuration, test harness, and lint/format config. Engine,
fault-lab, API, CLI, and MCP logic are implemented in later tasks.

## Setup (clean clone)

Requires Python 3.11+.

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Test

```bash
pytest -q
```

## Lint and format

```bash
ruff check .
black --check .
```
