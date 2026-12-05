# CLAUDE.md — Energy AI Hackathon (A binası)

Every Claude Code session in this project reads this file first.

## What we are building
A system that finds **electricity waste** in an administrative building ("A binası", Bakı,
18 600 m², 1 600 staff, Mon–Fri 08:00–18:00) from hourly meter data, quantifies it in kWh,
explains it, and exports a **findings table of at most 25 rows** in the exact format of
`docs/TEXNIKI_TAPSIRIQ.md`. On hackathon day (11 Dec) a **new, unseen dataset** is given and
the system must process it live with one command:

```
python run_pipeline.py --input <new_file.xlsx|csv> --output findings.xlsx
streamlit run app.py
```

## Source documents (read when relevant)
- `docs/TEXNIKI_TAPSIRIQ.md` — official task, findings format, scoring rules. **This wins over everything else.**
- `docs/STRATEJI_PLAN.md` — our strategy (ASHRAE 14 counterfactual baseline, LightGBM quantile q=0.50/q=0.85).
- `ARCHITECTURE.md` — modules, ownership, data flow, key modelling risks.
- `DATA_CONTRACTS.md` + `src/contracts.py` — the shared schema. Code against it, never guess another agent's code.
- `AGENT_COORDINATION.md` — how agents talk, status protocol, git rules.
- Data: `data/raw/Dataset_2025_ENERGY_AI_HACKATHON_v2.xlsx` (8 760 hourly rows, **9 metadata rows above the header**),
  `data/raw/Avadanliqlar_Uzre_Illik_Istehlak_2025_v2.xlsx` (6 equipment groups, annual kWh).

## How the scoring works (drives every design decision)
- A findings row counts if its period **overlaps the real waste period**, is **not more than 2× longer**
  than it, and the **day-part is correct**.
- Bonus if reported kWh is within **±30 %** of the real excess consumption.
- A row without evidence ("Sübut") is ignored. Duplicates / split pieces of one finding are merged.
- Energy & financial savings = 25 pts (largest), technical working = 20, problem detection = 20.

So: tight time windows, correct day-part labels, honest kWh, evidence on every row, ≤25 rows.

## Non-negotiable rules
1. **Stay in your lane.** Only edit files you own (see ARCHITECTURE.md → Ownership). Need a change elsewhere? `msg.sh <owner> "..."`.
2. **Contracts are law.** `src/contracts.py` and `DATA_CONTRACTS.md` belong to the Orchestrator. Propose changes, don't make them.
3. **No hard-coded column names, dates or values from the 2025 file** in pipeline code. The hidden dataset may differ (CSV vs XLSX, header row, column names/order, period length).
4. **No data leakage**: features only use the current and past hours.
5. **No fabricated metrics.** Every number in a report must come from code you ran. Write how to reproduce it.
6. **No placeholders / TODO stubs handed in as "done".** A module is done when it has tests that pass.
7. Commit small and often on your own branch (`agent/<name>`). Never push to or commit on `main` (Orchestrator only).
8. Talk to the human (Sənan) in **Azerbaijani**; code, comments, docstrings in English.

## Environment
- Python venv is shared: `/home/kanan/energy-ai/.venv` (activated automatically in each pane).
- Coordination dir (outside git, shared by all worktrees): `/home/kanan/energy-ai/coord`
- Helper scripts on PATH: `set_status.sh`, `msg.sh`, `handoff.sh`, `status.sh` (Orchestrator also: `integrate.sh`).
- Run tests: `python -m pytest -q`
