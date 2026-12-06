#!/usr/bin/env bash
# Build an offline wheelhouse (for the USB / venue without reliable Wi-Fi).
#   scripts/make_wheelhouse.sh            # downloads wheels for requirements.lock into ./wheels
# Offline install on the target machine (same OS/arch, Python 3.12):
#   python3 -m venv .venv && source .venv/bin/activate
#   pip install --no-index --find-links wheels -r requirements.lock
set -euo pipefail
cd "$(dirname "$0")/.."
pip download --only-binary=:all: -d wheels -r requirements.lock
echo "wheelhouse: $(ls wheels | wc -l) files, $(du -sh wheels | cut -f1)"
