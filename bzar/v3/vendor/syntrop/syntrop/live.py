"""Fetch, parse, and verify live status from the SYNTROP Cloudflare Worker."""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass, field
from typing import Any

DEFAULT_STATUS_URL = "https://syntrop.lasto.workers.dev/status.json"
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ModelMetric:
    name: str
    mae_tecu: float
    rmse_tecu: float
    bias_tecu: float
    n: int


@dataclass(frozen=True)
class HorizonMetric:
    horizon: str
    selected_by_cv: str
    cv_mae_selected: float
    test_mae_selected: float
    test_mae_ridge_enrichi: float
    test_mae_jepa_residuel: float
    coverage_q90: float


@dataclass(frozen=True)
class NextPrediction:
    issued_from_observation: str
    target_time_utc: str
    tec_tecu_predicted: float
    sigma_tecu: float
    status: str


@dataclass(frozen=True)
class FreeEnergySummary:
    sigma_tecu: float
    test_mean_f: float
    val_q95_f: float
    test_anomalies: int
    test_n: int


@dataclass(frozen=True)
class LiveStatusSummary:
    generated: str
    system: str
    data_rows: int
    data_from: str
    data_to: str
    data_source: str
    states: dict[str, str]
    test_unseen: list[ModelMetric]
    free_energy: FreeEnergySummary
    next_prediction: NextPrediction
    ledger_last_hash: str
    ledger_hash_valid: bool
    honesty: str
    evolution_data_rows: int | None = None
    evolution_horizons: list[HorizonMetric] = field(default_factory=list)
    evolution_next_experiment: str | None = None
    evolution_honesty: str | None = None


def verify_ledger_hash(hash_value: str) -> bool:
    """Validate that the published ledger head hash is a well-formed 64-char lowercase SHA-256 hex digest."""
    return bool(isinstance(hash_value, str) and _HEX64_RE.match(hash_value))


def parse_live_status(payload: dict[str, Any]) -> LiveStatusSummary:
    """Parse and validate a `status.json` payload from `syntrop.lasto.workers.dev`."""
    if not isinstance(payload, dict):
        raise ValueError("status payload must be a JSON object")

    data = payload.get("data") or {}
    unseen_raw = payload.get("test_unseen") or {}
    unseen: list[ModelMetric] = []
    for model_name, metrics in unseen_raw.items():
        unseen.append(
            ModelMetric(
                name=model_name,
                mae_tecu=float(metrics["mae_tecu"]),
                rmse_tecu=float(metrics["rmse_tecu"]),
                bias_tecu=float(metrics["bias_tecu"]),
                n=int(metrics["n"]),
            )
        )

    fe_raw = payload.get("free_energy") or {}
    free_energy = FreeEnergySummary(
        sigma_tecu=float(fe_raw["sigma_tecu"]),
        test_mean_f=float(fe_raw["test_mean_F"]),
        val_q95_f=float(fe_raw["val_q95_F"]),
        test_anomalies=int(fe_raw["test_anomalies"]),
        test_n=int(fe_raw["test_n"]),
    )

    pred_raw = payload.get("next_prediction") or {}
    next_prediction = NextPrediction(
        issued_from_observation=str(pred_raw["issued_from_observation"]),
        target_time_utc=str(pred_raw["target_time_utc"]),
        tec_tecu_predicted=float(pred_raw["tec_tecu_predicted"]),
        sigma_tecu=float(pred_raw["sigma_tecu"]),
        status=str(pred_raw["status"]),
    )

    ledger_hash = str(payload.get("ledger_last_hash", ""))
    evo_raw = payload.get("evolution") or {}
    horizons: list[HorizonMetric] = []
    for horizon, h_data in (evo_raw.get("horizons") or {}).items():
        horizons.append(
            HorizonMetric(
                horizon=str(horizon),
                selected_by_cv=str(h_data["selected_by_cv"]),
                cv_mae_selected=float(h_data["cv_mae_selected"]),
                test_mae_selected=float(h_data["test_mae_selected"]),
                test_mae_ridge_enrichi=float(h_data["test_mae_ridge_enrichi"]),
                test_mae_jepa_residuel=float(h_data["test_mae_jepa_residuel"]),
                coverage_q90=float(h_data["coverage_q90"]),
            )
        )

    return LiveStatusSummary(
        generated=str(payload["generated"]),
        system=str(payload["system"]),
        data_rows=int(data["rows"]),
        data_from=str(data["from"]),
        data_to=str(data["to"]),
        data_source=str(data["source"]),
        states={str(k): str(v) for k, v in (payload.get("states") or {}).items()},
        test_unseen=unseen,
        free_energy=free_energy,
        next_prediction=next_prediction,
        ledger_last_hash=ledger_hash,
        ledger_hash_valid=verify_ledger_hash(ledger_hash),
        honesty=str(payload.get("honesty", "")),
        evolution_data_rows=int(evo_raw["data_rows"]) if "data_rows" in evo_raw else None,
        evolution_horizons=horizons,
        evolution_next_experiment=str(evo_raw["next_experiment"]) if "next_experiment" in evo_raw else None,
        evolution_honesty=str(evo_raw["honesty"]) if "honesty" in evo_raw else None,
    )


def fetch_live_status(url: str = DEFAULT_STATUS_URL, timeout: float = 15.0) -> tuple[dict[str, Any], LiveStatusSummary]:
    """Fetch `status.json` over HTTPS and return both raw JSON and parsed summary."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "syntrop-cli/0.1.0 (+https://github.com/haynbroit-alt/syntrop)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    return raw, parse_live_status(raw)
