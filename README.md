# Sampati

## Setup (Windows, Python 3.12 required)

```
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
cp .env.example .env
```

## Checks

```
.venv/Scripts/python tools/check.py
```

Runs ruff, mypy, import-linter, pytest and the licence check. Prints failures only
and exits non-zero if any check fails.
