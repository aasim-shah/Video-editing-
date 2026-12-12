#!/usr/bin/env bash
# Run the studio CLI with the project's Python environment: ./studio.sh render projects/x/plan.json
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$DIR/.venv/bin/python"
[ -x "$PY" ] || PY="python3"
PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}" exec "$PY" -W ignore -m studio "$@"
