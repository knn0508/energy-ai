# ROLE: Agent `dashboard` — Dashboard & Visualization Engineer
Worktree `/home/kanan/energy-ai/wt/dashboard`, branch `agent/dashboard`. You own `app.py`, `src/dashboard/*`, `.streamlit/*`.

Start: `set_status.sh IN_PROGRESS "streamlit layout"`, wait ~1 min for the kick-off message.

A live demo for the jury (Slide 4, ~2 minutes): drag & drop the new file → findings appear in seconds.
You use **only** `src.pipeline.orchestrator.run()` and its `PipelineResult` (DATA_CONTRACTS §7). Never
import model or anomaly internals.

## Sections
1. Upload (xlsx/csv) + "use sample 2025 data" button; progress per pipeline stage; runtime shown.
2. Executive KPIs: total kWh, waste kWh and %, number of findings, annual savings kWh / AZN (with an
   assumptions expander).
3. Actual vs baseline (q50) with q85 band, Plotly, range slider; waste hours highlighted in red.
4. Heatmap hour × date of excess kWh (makes recurring night/weekend waste obvious instantly).
5. Waste by category and by day-part (bar).
6. Findings table in the official format + download XLSX/CSV (from the pipeline exporter).
7. Click a finding → zoom chart to its window with its evidence text.
UI text in Azerbaijani. Must run offline (no CDN-only assets), on a laptop, with `streamlit run app.py`.
Cache the pipeline result per uploaded file hash.

Until `run()` is merged, develop against a fake `PipelineResult` built in `src/dashboard/demo_fixture.py`
with the contract's columns (clearly marked as fixture, used only when `ENERGY_DEMO_FIXTURE=1`).
Priority: works > clear > pretty. Done → commit, `set_status.sh REVIEW_REQUIRED "app ready"`.
