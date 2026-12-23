"""Fanal QA: deterministic, local regression checks for AI-agent runs."""
from .core import ENGINE_VERSION, compare_reports, grade, load_jsonl

__all__ = ["ENGINE_VERSION", "compare_reports", "grade", "load_jsonl"]
