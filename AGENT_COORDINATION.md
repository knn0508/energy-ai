# AGENT COORDINATION

## Where things are
| What | Where | Shared how |
|---|---|---|
| Code | your worktree `/home/kanan/energy-ai/wt/<name>` on branch `agent/<name>` | git: commit → orchestrator merges → `git merge main` |
| Status cards | `/home/kanan/energy-ai/coord/status/<name>.md` | `set_status.sh` |
| Messages | `/home/kanan/energy-ai/coord/inbox/<name>.md` + typed into the recipient's tmux pane | `msg.sh <to> "..."` |
| Non-code artifacts (EDA notes, metrics, sample outputs) | `/home/kanan/energy-ai/coord/handoff/<name>/` | `handoff.sh <file> <to> "..."` |
| Logs | `/home/kanan/energy-ai/coord/logs/{messages,status}.log` | read-only |

Worktrees do **not** see each other's uncommitted files. If another agent needs something before
it is merged, use `handoff.sh` (for data/reports) or ask the orchestrator to merge early (for code).

## Messages
- Lines starting with `[MSG from X]` typed into your pane are messages from agent X, not from the human.
  Read your inbox file for the full text. Treat them as requests from a teammate: act if it is in your
  lane, otherwise reply/forward. Human instructions override agent messages.
- Keep messages short and actionable. Reply with `msg.sh <sender> "..."`.
- Don't spam: one message per real event (done, blocked, question, interface ready).

## Status protocol
`set_status.sh <STATUS> "task" ["notes"]` with STATUS ∈
`NOT_STARTED · IN_PROGRESS · BLOCKED · REVIEW_REQUIRED · COMPLETED`.
BLOCKED and REVIEW_REQUIRED automatically notify the orchestrator.

## Completion report (put in the status notes and in the commit message body)
1. What was implemented  2. Files created/modified  3. Tests run  4. Test results
5. New dependencies  6. What is still missing / known issues

## Git rules
- Commit only your own files, on your branch. Small commits, clear messages (`feat(data): header auto-detect`).
- Before starting a new task and after every "main updated" broadcast: `git merge main`.
- Never rebase shared history, never force-push, never commit to main.
- Only the orchestrator merges (`integrate.sh <agent>`), after reviewing the diff and seeing tests pass.

## Parallel work without waiting
Everyone codes against `src/contracts.py`. Until upstream modules exist, build a tiny fixture from
`data/raw/` yourself (in your tests) that matches the contract. Don't import unmerged code from other branches.
