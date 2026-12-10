"""Category, day part, cause wording and confidence for an event (owner: anomaly)."""
from __future__ import annotations

from src import contracts as C
from src.anomaly.domain_rules import describe, temp_regime
from src.anomaly.event_aggregator import Event


def day_part_of(ev: Event) -> str:
    """Official label: one day part, `bütün gün` for merged multi-part events."""
    dp = ev.day_part if len(set(ev.parts)) <= 1 else C.DP_ALLDAY
    assert dp in C.DAY_PARTS, dp
    return dp


def confidence(ev: Event) -> str:
    if ev.structural:
        return C.CONF_STRUCTURAL
    if ev.source == "model" and ev.n_hi >= 3 and ev.z_max >= 5 and not ev.small:
        return C.CONF_HIGH
    if ev.source == "rule" or ev.n_hi < 2:
        return C.CONF_LOW
    return C.CONF_MEDIUM


def categorize(ev: Event, temp_mean: float, peak_hour: int | None, cfg: dict,
               occupancy: str = "normal", nights_elevated: bool = True) -> dict:
    dp = day_part_of(ev)
    regime = temp_regime(temp_mean, cfg)
    category, cause, rec = describe(dp, regime, peak_hour, occupancy, nights_elevated)
    if ev.structural:
        category = "Struktur fərq (tövsiyə): " + category[0].lower() + category[1:]
        cause = "Daimi rejim fərqi, hadisə deyil — " + cause
        rec = "Tövsiyə: " + rec[0].lower() + rec[1:]
    return {"day_part": dp, "category": category, "probable_cause": cause,
            "recommendation": rec, "confidence": confidence(ev), "regime": regime}
