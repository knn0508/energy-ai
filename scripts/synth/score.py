"""Score a findings table against injected ground truth, mimicking the jury (TEXNIKI_TAPSIRIQ §5).

Jury rules implemented:
  * only the first MAX_FINDINGS (25) rows count;
  * a row with empty evidence ("Sübut") is ignored;
  * a row matches a true event if its period OVERLAPS the event, is NOT MORE THAN 2× LONGER than it,
    and its day-part equals the event's day-part (normalize_label, exact);
  * rows matching the same event (repeats / split pieces) count as ONE finding, their kWh summed;
  * kWh bonus if |Σ reported − true| ≤ 30 % of true.

Interpretation choices (the task text is not explicit — documented in reports/known_limitations.md):
  * resolution="day" (default): periods are whole calendar days [start date, end date], matching the
    template's "2025-__-__" columns; resolution="hour" uses hour stamps (end inclusive, +1 h).
  * the 2× check is applied per row; a row overlapping several events is assigned to the one it
    overlaps most (ties → earliest event).
  * unmatched rows overlapping a `known` window (real waste already in the base file) are not false
    positives; they are reported separately.

Usage:
    python -m scripts.synth.score --findings findings.xlsx --truth synth_combined.truth.json \
        [--known reports/eda_numbers.json] [--resolution day|hour] [--json out.json]
"""
from __future__ import annotations

from scripts.synth import utf8_stdout

import argparse
import json
from pathlib import Path

import pandas as pd

from src import contracts as C

KWH_TOL = 0.30
MAX_LEN_RATIO = 2.0


# ─────────────────────────── loading ───────────────────────────

def _norm_cols(df: pd.DataFrame) -> pd.DataFrame:
    """Accept the official export headers or the internal FINDING_FIELDS names."""
    inv = {C.normalize_label(v): k for k, v in C.EXPORT_MAP.items()}
    ren = {c: inv[C.normalize_label(c)] for c in df.columns if C.normalize_label(c) in inv}
    df = df.rename(columns=ren)
    missing = [k for k in ("start_time", "end_time", "day_part", "excess_kwh") if k not in df.columns]
    if missing:
        raise ValueError(f"findings table lacks {missing}; columns: {list(df.columns)}")
    if "evidence" not in df.columns:
        df["evidence"] = ""
    return df


def load_findings(src) -> pd.DataFrame:
    if isinstance(src, pd.DataFrame):
        return _norm_cols(src.copy())
    p = Path(src)
    if p.suffix.lower() == ".csv":
        df = pd.read_csv(p, encoding="utf-8-sig")
    else:
        df = pd.read_excel(p, sheet_name=0)   # official sheet is first
    return _norm_cols(df)


def load_truth(src) -> list[dict]:
    if isinstance(src, (list, dict)):
        t = src
    else:
        t = json.loads(Path(src).read_text(encoding="utf-8"))
    return t["events"] if isinstance(t, dict) else t


def load_known(src) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Known real-waste windows: list of {start,end}, or eda_numbers.json (uses report_windows)."""
    if src is None:
        return []
    t = src if isinstance(src, (list, dict)) else json.loads(Path(src).read_text(encoding="utf-8"))
    if isinstance(t, dict):
        t = t.get("report_windows", t.get("events", []))
    return [(pd.Timestamp(w["start"]).normalize(), pd.Timestamp(w["end"]).normalize()) for w in t]


# ─────────────────────────── interval maths ───────────────────────────

def _span(start, end, resolution: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Half-open [a, b) interval."""
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    if e < s:
        s, e = e, s
    if resolution == "day":
        return s.normalize(), e.normalize() + pd.Timedelta(days=1)
    return s.floor("h"), e.floor("h") + pd.Timedelta(hours=1)


def _overlap(a, b) -> pd.Timedelta:
    return max(pd.Timedelta(0), min(a[1], b[1]) - max(a[0], b[0]))


# ─────────────────────────── scoring ───────────────────────────

def score(findings, truth, known=None, resolution: str = "day") -> dict:
    f = load_findings(findings).reset_index(drop=True)
    events = load_truth(truth)
    known_w = [(a, b + pd.Timedelta(days=1)) for a, b in load_known(known)]

    n_rows_in = len(f)
    f = f.head(C.MAX_FINDINGS)
    has_ev = f["evidence"].fillna("").astype(str).str.strip() != ""
    f["excess_kwh"] = pd.to_numeric(f["excess_kwh"], errors="coerce").fillna(0.0)

    ev_spans = [_span(e["start"], e["end"], resolution) for e in events]
    groups: dict[int, list[int]] = {i: [] for i in range(len(events))}
    rows = []
    for i, r in f.iterrows():
        rec = {"row": i + 1, "start": str(r["start_time"]), "end": str(r["end_time"]),
               "day_part": str(r["day_part"]), "kwh": float(r["excess_kwh"]), "status": None, "event": None}
        rows.append(rec)
        if not has_ev[i]:
            rec["status"] = "ignored_no_evidence"
            continue
        try:
            rs = _span(r["start_time"], r["end_time"], resolution)
        except (ValueError, TypeError):
            rec["status"] = "unparseable_dates"
            continue
        rlen = rs[1] - rs[0]
        best, best_ov, reasons = None, pd.Timedelta(0), []
        for j, (e, es) in enumerate(zip(events, ev_spans)):
            ov = _overlap(rs, es)
            if ov <= pd.Timedelta(0):
                continue
            if C.normalize_label(r["day_part"]) != C.normalize_label(e["day_part"]):
                reasons.append(f"wrong_day_part:{e['name']}")
                continue
            if rlen > MAX_LEN_RATIO * (es[1] - es[0]):
                reasons.append(f"too_long:{e['name']}")
                continue
            if ov > best_ov:
                best, best_ov = j, ov
        if best is not None:
            rec["status"], rec["event"] = "match", events[best]["name"]
            groups[best].append(i)
        elif reasons:
            rec["status"] = reasons[0]
        elif any(_overlap(rs, (a, b)) > pd.Timedelta(0) for a, b in known_w):
            rec["status"] = "known_real_waste"
        else:
            rec["status"] = "false_positive"

    per_event = []
    for j, e in enumerate(events):
        idx = groups[j]
        rep = float(f.loc[idx, "excess_kwh"].sum()) if idx else 0.0
        err = (rep - e["kwh"]) / e["kwh"] if e["kwh"] else None
        per_event.append({"name": e["name"], "day_part": e["day_part"], "start": e["start"], "end": e["end"],
                          "true_kwh": e["kwh"], "detected": bool(idx), "n_rows": len(idx),
                          "reported_kwh": round(rep, 1),
                          "kwh_rel_error": None if not idx or err is None else round(err, 3),
                          "kwh_bonus": bool(idx) and err is not None and abs(err) <= KWH_TOL})
    n_det = sum(p["detected"] for p in per_event)
    st = pd.Series([r["status"] for r in rows], dtype=object)
    n_match = int((st == "match").sum())
    n_fp = int((st == "false_positive").sum() + st.str.startswith(("wrong_day_part", "too_long")).sum())
    n_known = int((st == "known_real_waste").sum())
    prec_den = n_match + n_fp
    return {
        "resolution": resolution,
        "n_rows_input": n_rows_in, "n_rows_scored": len(f), "over_25_rows": n_rows_in > C.MAX_FINDINGS,
        "n_ignored_no_evidence": int((st == "ignored_no_evidence").sum()),
        "n_events": len(events), "n_detected": n_det,
        "recall": round(n_det / len(events), 3) if events else None,
        "n_matched_rows": n_match, "n_false_positive_rows": n_fp, "n_known_real_rows": n_known,
        # precision over rows (split pieces each count as a correct row); known real waste excluded
        "row_precision": round(n_match / prec_den, 3) if prec_den else None,
        "n_kwh_bonus": sum(p["kwh_bonus"] for p in per_event),
        "true_kwh_total": round(sum(e["kwh"] for e in events), 1),
        "reported_kwh_on_detected": round(sum(p["reported_kwh"] for p in per_event), 1),
        "events": per_event, "rows": rows,
    }


def format_report(s: dict) -> str:
    out = [f"resolution={s['resolution']}  rows={s['n_rows_scored']}/{s['n_rows_input']}"
           f"{'  (>25 rows: extra ignored)' if s['over_25_rows'] else ''}  no-evidence={s['n_ignored_no_evidence']}",
           f"recall {s['n_detected']}/{s['n_events']} = {s['recall']}   row precision {s['row_precision']} "
           f"(FP {s['n_false_positive_rows']}, known-real {s['n_known_real_rows']})   kWh bonus {s['n_kwh_bonus']}/{s['n_events']}",
           f"{'event':<20} {'day_part':<14} {'true kWh':>9} {'reported':>9} {'err':>7}  rows bonus"]
    for p in s["events"]:
        err = "" if p["kwh_rel_error"] is None else f"{p['kwh_rel_error']:+.0%}"
        out.append(f"{p['name']:<20} {p['day_part']:<14} {p['true_kwh']:>9.0f} {p['reported_kwh']:>9.0f} {err:>7}  "
                   f"{p['n_rows']:>4} {'yes' if p['kwh_bonus'] else '-'}")
    return "\n".join(out)


def main(argv=None):
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--findings", required=True)
    ap.add_argument("--truth", required=True)
    ap.add_argument("--known", default=None, help="known real-waste windows (eda_numbers.json or list JSON)")
    ap.add_argument("--resolution", choices=["day", "hour"], default="day")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    s = score(a.findings, a.truth, a.known, a.resolution)
    print(format_report(s))
    if a.json:
        Path(a.json).write_text(json.dumps(s, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
