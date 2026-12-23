"""SYNTROP: Non-human cyber-physical AI verification, GloTEC stats, and unit-economics tools."""

from syntrop.economics import PROFILES, EconomicsProfile, StressTestResult, list_profiles, stress_test
from syntrop.glotec import GloTecStats, compare_prediction, compute_glotec_stats, fetch_latest_glotec
from syntrop.live import LiveStatusSummary, fetch_live_status, parse_live_status, verify_ledger_hash

__all__ = [
    "PROFILES",
    "EconomicsProfile",
    "StressTestResult",
    "list_profiles",
    "stress_test",
    "GloTecStats",
    "compare_prediction",
    "compute_glotec_stats",
    "fetch_latest_glotec",
    "LiveStatusSummary",
    "fetch_live_status",
    "parse_live_status",
    "verify_ledger_hash",
]
__version__ = "0.1.0"
