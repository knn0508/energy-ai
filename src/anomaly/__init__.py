"""Waste detection: segments → events → ≤25 findings (owner: anomaly)."""
from src.anomaly.domain_rules import DEFAULT_CONFIG, make_config
from src.anomaly.findings_generator import build_events, generate_findings

__all__ = ["generate_findings", "build_events", "DEFAULT_CONFIG", "make_config"]
