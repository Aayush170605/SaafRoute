#!/bin/bash
# Starts SaafRoute on this laptop. Safe to run again and again: it only does what is missing.
#
#   ./start.sh          set up if needed, then open the map
#   ./start.sh test     run the tests and the go or no-go check instead
#   ./start.sh fresh    build the map data again, then open the map
#
# It never touches Git or Docker, and never prints your keys.
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONWARNINGS=ignore PYTHONUNBUFFERED=1
PYTHON=.venv/bin/python
MODE="${1:-run}"

case "$MODE" in run|test|fresh) ;; *) echo "Use: ./start.sh, ./start.sh test or ./start.sh fresh"; exit 1 ;; esac

# 1. Python 3.12 in its own folder, so nothing else on the laptop changes
if [ ! -x "$PYTHON" ]; then
  if ! command -v python3.12 >/dev/null; then
    echo "Python 3.12 is missing. Install it from https://www.python.org/downloads/ and run this again."
    exit 1
  fi
  echo "Setting up Python (first time only)"
  python3.12 -m venv .venv
fi

# 2. Packages, only when the list has changed since last time
if ! cmp -s prototype/requirements.txt .venv/installed.txt; then
  echo "Installing packages (a few minutes the first time)"
  "$PYTHON" -m pip install --quiet --disable-pip-version-check -r prototype/requirements.txt
  cp prototype/requirements.txt .venv/installed.txt
fi

# 3. A place for your keys. Everything except live air works without one.
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Made .env. Add your free OpenAQ key there to see live air readings."
fi

# 4. Roads, crashes and speeds
if [ "$MODE" = fresh ]; then "$PYTHON" -m prototype.build --fresh; else "$PYTHON" -m prototype.build; fi

# 5. Go
if [ "$MODE" = test ]; then
  "$PYTHON" -m pytest -q prototype
  "$PYTHON" -m prototype.gate
else
  exec "$PYTHON" -m prototype.server
fi
