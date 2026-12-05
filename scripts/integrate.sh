#!/usr/bin/env bash
# Orchestrator only: merge an agent branch into main after review, run tests, then
# tell every agent to sync.
#   integrate.sh <agent> [--no-test]
set -euo pipefail
MAIN="${MAIN:-/home/kanan/energy-ai/main}"
A="${1:?agent name}"
cd "$MAIN"
[ "$(git branch --show-current)" = main ] || { echo "main branch-də deyilsən"; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "main-də commit olunmamış dəyişiklik var"; exit 1; }
echo "── agent/$A → main (fayllar):"
git diff --stat "main...agent/$A"
git merge --no-ff -m "merge: agent/$A" "agent/$A"
if [ "${2:-}" != "--no-test" ] && [ -d tests ]; then
  PY="$(command -v python || command -v python3)"
  set +e; "$PY" -m pytest -q; rc=$?; set -e
  # 5 = no tests collected yet (early days) → not a failure
  if [ $rc -ne 0 ] && [ $rc -ne 5 ]; then
    echo "❌ testlər keçmədi — 'git reset --hard HEAD~1' ilə geri qaytara bilərsən"; exit 1
  fi
fi
"$(dirname "$0")/msg.sh" all "main updated (merged agent/$A). Run: git merge main   in your worktree before continuing." || true
echo "✅ agent/$A inteqrasiya olundu"
