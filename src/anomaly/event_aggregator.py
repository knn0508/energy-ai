"""Group scored segments into events (owner: anomaly).

An event = a run of segments of ONE day part (and one residual source) that are consecutive in
that day part's own sequence (workday 08–17 segments skip weekends, etc.). One recurring daily
problem → one event, start = first strongly elevated segment, end = last one (tight window).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src import contracts as C


@dataclass
class Event:
    day_part: str
    source: str
    segs: list[int]                       # segment ids (hourly `seg`)
    start: pd.Timestamp
    end: pd.Timestamp                     # timestamp of the last hour
    kwh: float                            # signed Σ(actual − reference) over valid hours
    actual_sum: float
    base_sum: float
    n_valid: int
    n_hi: int
    z_max: float
    parts: list[str] = field(default_factory=list)  # constituent day parts (for "bütün gün")
    structural: bool = False   # rule run without event edges (constant pattern over the period)

    @property
    def rel(self) -> float:
        return self.kwh / self.base_sum if self.base_sum > 0 else np.nan


def _max_gap(cfg: dict, dp: str) -> pd.Timedelta:
    g = cfg["max_gap_days"]
    return pd.Timedelta(days=float(g.get(dp, g["default"])))


def _trim(seq: pd.DataFrame, r: list[int]) -> list[int]:
    while r and not seq.iloc[r[-1]]["hi"]:
        r = r[:-1]
    while r and not seq.iloc[r[0]]["hi"]:
        r = r[1:]
    return r


def _cp_split(seq: pd.DataFrame, r: list[int], cfg: dict) -> list[list[int]]:
    """Split a run at a sharp level step (two different problems back to back).

    Best single split by t-statistic of the mean difference; accepted only when t ≥ cp_min_t AND
    the step is large relative to the higher level (≥ cp_min_rel_step), so a gradual ramp inside
    one problem is not cut. Recursive; pieces are re-trimmed to strongly elevated ends.
    """
    n = len(r)
    m = cfg["cp_min_segments"]
    if n < 2 * m:
        return [r]
    x = seq.iloc[r]["resid_mean"].to_numpy(float)
    sig = float(np.nanmedian(seq.iloc[r]["sigma"]))
    best, k_best = 0.0, None
    for k in range(m, n - m + 1):
        a, b = x[:k], x[k:]
        t = abs(a.mean() - b.mean()) / (sig * np.sqrt(1 / len(a) + 1 / len(b)))
        if t > best:
            best, k_best = t, k
    if k_best is None or best < cfg["cp_min_t"]:
        return [r]
    a, b = x[:k_best].mean(), x[k_best:].mean()
    if abs(a - b) / max(abs(a), abs(b), 1e-9) < cfg["cp_min_rel_step"]:
        return [r]
    out = []
    for piece in (r[:k_best], r[k_best:]):
        piece = _trim(seq, piece)
        if piece:
            out.extend(_cp_split(seq, piece, cfg))
    return out


def _runs(seq: pd.DataFrame, cfg: dict) -> list[list[int]]:
    """Row positions of candidate runs in one (source, day part) sequence, already trimmed."""
    runs, cur, bridged, last_end = [], [], [], None
    max_gap = _max_gap(cfg, seq["day_part"].iloc[0]) if len(seq) else None

    def close():
        nonlocal cur, bridged
        r = _trim(seq, cur)
        if r:
            runs.extend(_cp_split(seq, r, cfg))
        cur, bridged = [], []

    for i in range(len(seq)):
        s = seq.iloc[i]
        if s["n_valid"] == 0:          # no data: neither extends nor breaks the run
            continue
        if cur and last_end is not None and s["start"] - last_end > max_gap:
            close()
        if s["lo"]:
            cur.extend(bridged)
            bridged = []
            cur.append(i)
        elif cur and s["pos"] and len(bridged) < cfg["max_bridge"]:
            bridged.append(i)
        else:
            close()
        last_end = s["end"]
    close()
    return runs


def aggregate(seg: pd.DataFrame, cfg: dict, total_kwh: float) -> list[Event]:
    """Turn scored segments into accepted events (before all-day merge / dedupe)."""
    events: list[Event] = []
    if seg is None or seg.empty:
        return events
    min_kwh = max(cfg["min_kwh_abs"], cfg["min_kwh_frac"] * max(total_kwh, 0.0))
    for (src, dp), seq in seg.groupby(["source", "day_part"], sort=False):
        seq = seq.sort_values("start").reset_index(drop=True)
        for r in _runs(seq, cfg):
            rs = seq.iloc[r]
            n_hi = int(rs["hi"].sum())
            z_max = float(rs["z"].max())
            kwh = float(rs["resid_sum"].sum())
            base = float(rs["base_sum"].sum())
            if n_hi < cfg["min_hi_segments"] and z_max < cfg["z_single"]:
                continue
            if kwh < min_kwh or base <= 0 or kwh / base < cfg["min_run_rel"]:
                continue
            ev = _event(rs, dp, src)
            if src == "rule":
                avail = seq[seq["n_valid"] > 0]
                period = (avail["end"].max() - avail["start"].min()).total_seconds()
                ev.structural = period > 0 and \
                    (ev.end - ev.start).total_seconds() >= cfg["structural_min_share"] * period
            events.append(ev)
    return events


def _event(rs: pd.DataFrame, dp: str, src: str) -> Event:
    return Event(day_part=dp, source=src, segs=rs["seg"].astype(int).tolist(),
                 start=rs["start"].min(), end=rs["end"].max(), kwh=float(rs["resid_sum"].sum()),
                 actual_sum=float(rs["actual_sum"].sum()), base_sum=float(rs["base_sum"].sum()),
                 n_valid=int(rs["n_valid"].sum()), n_hi=int(rs["hi"].sum()), z_max=float(rs["z"].max()),
                 parts=[dp])


def _overlap(a: Event, b: Event) -> float:
    """Overlap of the two windows as a share of the shorter one."""
    lo, hi = max(a.start, b.start), min(a.end, b.end)
    inter = (hi - lo).total_seconds()
    if inter < 0:
        return 0.0
    short = min((a.end - a.start).total_seconds(), (b.end - b.start).total_seconds())
    return 1.0 if short <= 0 else inter / short


def _jaccard(a: Event, b: Event) -> float:
    """Intersection / union of the two windows (similar windows, not one inside a much longer one)."""
    inter = (min(a.end, b.end) - max(a.start, b.start)).total_seconds()
    union = (max(a.end, b.end) - min(a.start, b.start)).total_seconds()
    return 0.0 if inter < 0 or union <= 0 else inter / union


def _combine(evs: list[Event], day_part: str) -> Event:
    return Event(day_part=day_part, source="+".join(sorted({e.source for e in evs})),
                 segs=sorted({s for e in evs for s in e.segs}),
                 start=min(e.start for e in evs), end=max(e.end for e in evs),
                 kwh=sum(e.kwh for e in evs), actual_sum=sum(e.actual_sum for e in evs),
                 base_sum=sum(e.base_sum for e in evs), n_valid=sum(e.n_valid for e in evs),
                 n_hi=sum(e.n_hi for e in evs), z_max=max(e.z_max for e in evs),
                 parts=sorted({p for e in evs for p in e.parts}))


def _consensus(evs: list[Event], seg: pd.DataFrame) -> Event:
    """Combine day-part events into one `bütün gün` event over the window the parts agree on.

    Each part is trimmed to [median start date, median end date] of the parts, so a part that runs
    longer because it touches a neighbouring, independent problem does not stretch the row.
    """
    m = seg[seg["source"] == "model"].set_index("seg")
    # a night segment starts at 23:00 the day before: date each run by its first segment's END and
    # its last segment's START (the calendar day holding most of those hours)
    firsts = [m.loc[min(e.segs), "end"].normalize() for e in evs if min(e.segs) in m.index]
    lasts = [m.loc[max(e.segs), "start"].normalize() for e in evs if max(e.segs) in m.index]
    if not firsts or not lasts:
        return _combine(evs, C.DP_ALLDAY)
    s0 = pd.Series(firsts).median().normalize()
    s1 = pd.Series(lasts).median().normalize() + pd.Timedelta(days=1)
    trimmed = []
    for e in evs:
        rs = m.loc[[s for s in e.segs if s in m.index]]
        rs = rs[(rs["end"] >= s0) & (rs["start"] < s1)].reset_index()
        if len(rs):
            trimmed.append(_event(rs, e.day_part, e.source))
    return _combine(trimmed or evs, C.DP_ALLDAY)


def merge_all_day(events: list[Event], cfg: dict, seg: pd.DataFrame | None = None) -> list[Event]:
    """Model events of ≥ N different day parts with similar windows (IoU) → one `bütün gün` event."""
    model = [e for e in events if e.source == "model"]
    rest = [e for e in events if e.source != "model"]
    n = len(model)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if model[i].day_part != model[j].day_part and _jaccard(model[i], model[j]) >= cfg["allday_min_overlap"]:
                parent[find(i)] = find(j)
    groups: dict[int, list[Event]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(model[i])
    out = list(rest)
    for g in groups.values():
        if len({e.day_part for e in g}) >= cfg["allday_min_parts"]:
            out.append(_consensus(g, seg) if seg is not None else _combine(g, C.DP_ALLDAY))
        else:
            out.extend(g)
    return out


def allday_days(events: list[Event], seg: pd.DataFrame, cfg: dict, total_kwh: float = 0.0) -> list[Event]:
    """Short all-day problems that mix workdays and days off (e.g. Thu–Sat), found per calendar day.

    Each model segment is dated by the day holding its last hour (a night 23:00–04:59 belongs to the
    morning it ends in). A workday is "all-day elevated" when ≥ allday_day_min_lo of its parts are
    elevated, work hours included, and ≥ allday_day_min_hi OFF-hour parts are strongly elevated by
    ≥ allday_off_min_rel (a work-hour block with slightly warm nights is not an all-day problem);
    a non-working day when its segment is strongly elevated by ≥ allday_off_min_rel.
    Consecutive such days (≥ allday_min_days, ≥ 1 workday) → one `bütün gün` event, if it passes the
    usual kWh / relative-excess acceptance. Non-structural events lying mostly inside its window are
    replaced by it; hours of events that are kept are excluded from it (nothing counted twice).
    """
    m = seg[(seg["source"] == "model") & (seg["n_valid"] > 0)].copy()
    if m.empty:
        return events
    min_kwh = max(cfg["min_kwh_abs"], cfg["min_kwh_frac"] * max(total_kwh, 0.0))
    m["day"] = m["end"].dt.normalize()
    rows = []
    for day, g in m.groupby("day", sort=True):
        big = g["hi"] & (g["rel"] >= cfg["allday_off_min_rel"])
        nw = bool((g["day_part"] == C.DP_NONWORKDAY).all())
        if nw:
            ok = bool(big.all())
        else:
            wd = g["day_part"] != C.DP_NONWORKDAY
            off = wd & g["day_part"].isin([C.DP_NIGHT, C.DP_EARLY, C.DP_EVENING])
            ok = int(g.loc[wd, "lo"].sum()) >= cfg["allday_day_min_lo"] \
                and int(big[off].sum()) >= cfg["allday_day_min_hi"] \
                and bool(g.loc[g["day_part"] == C.DP_WORK, "lo"].any())
        rows.append((day, ok, not nw, g["seg"].astype(int).tolist()))

    def accept(ev: Event) -> bool:
        return ev.kwh >= min_kwh and ev.base_sum > 0 and ev.kwh / ev.base_sum >= cfg["min_run_rel"]

    def build(segs: list[int]) -> Event:
        ev = _event(m[m["seg"].isin(segs)].reset_index(drop=True), C.DP_ALLDAY, "model")
        ev.parts = sorted(set(m.loc[m["seg"].isin(segs), "day_part"]))
        return ev

    found, run = [], []

    def close():
        if len(run) >= cfg["allday_min_days"] and any(r[2] for r in run):
            ev = build([s for r in run for s in r[3]])
            if accept(ev):
                found.append(ev)

    for r in rows:
        if r[1] and run and (r[0] - run[-1][0]).days == 1:
            run.append(r)
        else:
            close()
            run = [r] if r[1] else []
    close()
    if not found:
        return events
    kept = [e for e in events if e.structural or not any(_inside(e, a) >= 0.5 for a in found)]
    used = {s for e in kept if not e.structural for s in e.segs}
    new = [build(rest) for a in found if (rest := [s for s in a.segs if s not in used])]
    return kept + new


def _inside(e: Event, a: Event) -> float:
    """Share of e's window that lies inside a's window."""
    inter = (min(e.end, a.end) - max(e.start, a.start)).total_seconds()
    dur = (e.end - e.start).total_seconds()
    if inter < 0:
        return 0.0
    return 1.0 if dur <= 0 else inter / dur


def dedupe(events: list[Event]) -> list[Event]:
    """Same day part + overlapping ≥ 50 % → keep one event (no double counting).

    Model events win over rule events (calibrated counterfactual, tight window), then larger kWh.
    """
    kept: list[Event] = [e for e in events if e.structural]   # never compete with events
    for e in sorted([e for e in events if not e.structural], key=lambda e: (e.source != "model", -e.kwh)):
        if any(not k.structural and k.day_part == e.day_part and _overlap(k, e) >= 0.5 for k in kept):
            continue
        kept.append(e)
    return kept
