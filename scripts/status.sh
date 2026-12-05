#!/usr/bin/env bash
# Print the team status board.
COORD="${COORD:-/home/kanan/energy-ai/coord}"
MAIN="${MAIN:-/home/kanan/energy-ai/main}"
printf '\033[1m⚡ ENERGY AI — TEAM STATUS   %s\033[0m\n\n' "$(date '+%F %T')"
printf '%-13s %-16s %-20s %s\n' AGENT STATUS UPDATED TASK
printf '%.0s─' $(seq 1 100); echo
for a in orchestrator data features ml anomaly pipeline dashboard qa; do
  f="$COORD/status/$a.md"; [ -f "$f" ] || continue
  st=$(sed -n 's/^STATUS: //p' "$f"); up=$(sed -n 's/^UPDATED: //p' "$f"); tk=$(sed -n 's/^TASK: //p' "$f")
  case "$st" in
    COMPLETED) c=32;; IN_PROGRESS) c=36;; REVIEW_REQUIRED) c=33;; BLOCKED) c=31;; *) c=90;;
  esac
  printf '%-13s \033[%sm%-16s\033[0m %-20s %s\n' "$a" "$c" "$st" "$up" "$(echo "$tk" | cut -c1-60)"
done
echo
echo "── son mesajlar"
tail -n 8 "$COORD/logs/messages.log" 2>/dev/null | cut -c1-150 || true
echo
echo "── branch-lər (main-dən irəlidə olan commit sayı)"
for a in data features ml anomaly pipeline dashboard qa; do
  n=$(git -C "$MAIN" rev-list --count "main..agent/$a" 2>/dev/null || echo "?")
  printf '  agent/%-10s +%s\n' "$a" "$n"
done
