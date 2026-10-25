#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Install the committed dependency versions into the active workspace Python.
# Do not create a separate environment or run database migrations here.
requirements="$(mktemp)"
trap 'rm -f "$requirements"' EXIT
uv export --locked --no-dev --no-emit-project --format requirements-txt > "$requirements"
uv pip install --python "$(command -v python)" --require-hashes -r "$requirements"
python -m compileall -q app.py main.py content_loader.py db.py roles
