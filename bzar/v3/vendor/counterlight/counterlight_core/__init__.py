"""Counterlight v0: offline, evidence-bounded discovery and signal-state core."""

from .engine import ENGINE_VERSION, PROFILE_VERSION, SnapshotError, classify_signal, generate_query_frames
from .extensions import (
    BROAD_RESEARCH_AVENUES,
    analyze,
    assess_prior_art,
    evaluate_axis_novelty,
    evaluate_repeated_observations,
    zero_cost_policy,
)

__all__ = [
    "ENGINE_VERSION",
    "PROFILE_VERSION",
    "SnapshotError",
    "BROAD_RESEARCH_AVENUES",
    "analyze",
    "assess_prior_art",
    "classify_signal",
    "evaluate_axis_novelty",
    "evaluate_repeated_observations",
    "generate_query_frames",
    "zero_cost_policy",
]
