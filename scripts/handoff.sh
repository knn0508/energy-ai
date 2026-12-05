#!/usr/bin/env bash
# Share a non-code artifact (EDA findings, metrics json, sample output) with other agents
# without waiting for a merge. Copies the file into coord/handoff/<agent>/ and notifies.
#   handoff.sh <file> <to|all> "what it is"
set -euo pipefail
COORD="${COORD:-/home/kanan/energy-ai/coord}"
NAME="${AGENT_NAME:?AGENT_NAME not set}"
F="${1:?file}"; TO="${2:?to}"; WHAT="${3:-}"
mkdir -p "$COORD/handoff/$NAME"
cp "$F" "$COORD/handoff/$NAME/"
"$(dirname "$0")/msg.sh" "$TO" "handoff from $NAME: $COORD/handoff/$NAME/$(basename "$F") — $WHAT"
