#!/usr/bin/env bash
# Update this agent's status card.
#   set_status.sh <NOT_STARTED|IN_PROGRESS|BLOCKED|REVIEW_REQUIRED|COMPLETED> "short task description" ["notes"]
set -euo pipefail
COORD="${COORD:-/home/kanan/energy-ai/coord}"
NAME="${AGENT_NAME:?AGENT_NAME not set}"
ST="${1:?status}"; TASK="${2:-}"; NOTES="${3:-}"
case "$ST" in NOT_STARTED|IN_PROGRESS|BLOCKED|REVIEW_REQUIRED|COMPLETED) ;; *) echo "bad status: $ST"; exit 1;; esac
{
  echo "STATUS: $ST"
  echo "TASK: $TASK"
  echo "UPDATED: $(date '+%F %T')"
  [ -n "$NOTES" ] && printf 'NOTES:\n%s\n' "$NOTES"
} > "$COORD/status/$NAME.md"
printf '%s | %s | %s | %s\n' "$(date '+%F %T')" "$NAME" "$ST" "$TASK" >> "$COORD/logs/status.log"
# Notify orchestrator on state changes that need attention
if [ "$NAME" != "orchestrator" ] && { [ "$ST" = REVIEW_REQUIRED ] || [ "$ST" = BLOCKED ]; }; then
  "$(dirname "$0")/msg.sh" orchestrator "$NAME is $ST: $TASK" >/dev/null || true
fi
echo "✓ $NAME → $ST"
