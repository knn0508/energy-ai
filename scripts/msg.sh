#!/usr/bin/env bash
# Send a message to another agent (or "all" / "human").
#   msg.sh <to> "message text"
# The full message is appended to coord/inbox/<to>.md (durable log),
# and a one-line notification is typed into the recipient's tmux pane.
set -euo pipefail
COORD="${COORD:-/home/kanan/energy-ai/coord}"
FROM="${AGENT_NAME:-human}"
[ $# -ge 2 ] || { echo "usage: msg.sh <agent|all|human> \"message\""; exit 1; }
TO="$1"; shift; MSG="$*"
NAMES="orchestrator data features ml anomaly pipeline dashboard qa human"

send_one() {
  local t="$1" id short
  [ "$t" = "$FROM" ] && return 0
  printf '\n### %s | from: %s → %s\n%s\n' "$(date '+%F %T')" "$FROM" "$t" "$MSG" >> "$COORD/inbox/$t.md"
  printf '%s | %s → %s | %s\n' "$(date '+%F %T')" "$FROM" "$t" "$(echo "$MSG" | tr '\n' ' ' | cut -c1-160)" >> "$COORD/logs/messages.log"
  [ "$t" = "human" ] && return 0
  id=$(awk -v n="$t" '$1==n{print $2}' "$COORD/panes.tsv" 2>/dev/null || true)
  [ -n "$id" ] || { echo "⚠ $t pane tapılmadı (yalnız inbox-a yazıldı)"; return 0; }
  short=$(echo "$MSG" | tr '\n' ' ' | cut -c1-300)
  if [ ${#MSG} -gt 300 ]; then short="$short … (full text: $COORD/inbox/$t.md)"; fi
  tmux send-keys -t "$id" -l "[MSG from $FROM] $short"
  sleep 0.3
  tmux send-keys -t "$id" Enter
}

if [ "$TO" = "all" ]; then
  for n in $NAMES; do [ "$n" = human ] || send_one "$n"; done
else
  case " $NAMES " in *" $TO "*) send_one "$TO";; *) echo "naməlum agent: $TO ($NAMES)"; exit 1;; esac
fi
echo "✓ sent to $TO"
