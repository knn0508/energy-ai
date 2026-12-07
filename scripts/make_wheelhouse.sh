#!/usr/bin/env bash
# Build an offline wheelhouse (for the USB / venue without reliable Wi-Fi).
#   scripts/make_wheelhouse.sh             # Linux/WSL, current Python      -> ./wheels
#   scripts/make_wheelhouse.sh --windows   # 64-bit Windows, Python 3.12/3.13 -> ./wheels-windows
# Offline install, Linux/WSL:
#   python3 -m venv .venv && source .venv/bin/activate
#   pip install --no-index --find-links wheels -r requirements.lock
# Offline install, Windows (PowerShell, in the project folder):
#   py -3.13 -m venv .venv ; .venv\Scripts\activate ; $env:PYTHONUTF8=1
#   pip install --no-index --find-links wheels-windows -r requirements.lock colorama
set -euo pipefail
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--windows" ]; then
  out=wheels-windows
  # colorama: Windows-only dependency (click, pytest) that a lock frozen on Linux does not list
  for v in 3.12 3.13; do
    pip download --only-binary=:all: --platform win_amd64 --python-version "$v" --implementation cp \
      -d "$out" -r requirements.lock colorama
  done
else
  out=wheels
  pip download --only-binary=:all: -d "$out" -r requirements.lock
fi
echo "wheelhouse $out: $(ls "$out" | wc -l) files, $(du -sh "$out" | cut -f1)"
