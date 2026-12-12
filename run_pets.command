#!/bin/bash
# Desktop Pets: the first run sets up a private Python environment, then starts the pets.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Setting up Desktop Pets (one time)..."
  python3 -m venv .venv || { echo "Python 3.10 or newer is required: https://www.python.org/downloads/"; read -r; exit 1; }
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt || { echo "Install failed, see above."; read -r; exit 1; }
fi
nohup .venv/bin/python src/pets.py >/dev/null 2>&1 &
echo "Desktop Pets is running: look for the pet icon in the menu bar. You can close this window."
