"""SYNTROP live oracle: 3-hourly self-verifying NOAA GloTEC forecast ledger (stdlib only).

Each cycle:
1. Fetches the latest NOAA SWPC GloTEC 2D URT grid and the NOAA planetary Kp index.
2. Scores every earlier prediction whose target time has passed (verification records).
3. Emits a new +3 h baseline forecast for the Montpellier cell [2.5, 43.75].
4. Appends everything to an append-only SHA-256 hash-chained JSONL ledger.
5. Optionally anchors each entry_hash with an independent third-party RFC 3161 TSA token (.tsr).

Forecast formula (transparent baseline, NOT a neural network):
    slope = (tec_now - tec_prev) / hours_between   (0.0 on the bootstrap cycle)
    predicted = max(0, tec_now + DAMPING * slope * HORIZON_H)   with DAMPING = 0.5, HORIZON_H = 3
i.e. damped persistence. The uncertainty band 2.54 TECU comes from the v1 test sigma (2.5396).

GNSS/RTK risk level (deterministic heuristic thresholds, not a certified product):
    HIGH      if Kp >= 7 or |dTEC/dt| >= 3.0 TECU/h
    ELEVATED  if Kp >= 5 or |dTEC/dt| >= 1.5 TECU/h
    MODERATE  if Kp >= 4 or |dTEC/dt| >= 0.75 TECU/h
    LOW       otherwise (Kp unknown counts as no Kp signal)
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from syntrop.glotec import NOAA_BASE_URL, compute_glotec_stats, fetch_glotec_index
from syntrop.tsa import request_rfc3161_timestamp, verify_rfc3161_token

logger = logging.getLogger(__name__)

KP_URL = f"{NOAA_BASE_URL}/products/noaa-planetary-k-index.json"
TARGET_LON, TARGET_LAT = 2.5, 43.75
HORIZON_H = 3.0
DAMPING = 0.5
UNCERTAINTY_BAND_TECU = 2.54
GENESIS_HASH = "0" * 64
UA = {"User-Agent": "syntrop-oracle/0.1 (+https://github.com/haynbroit-alt/SYNTROP)"}
FORMULA = "predicted = max(0, tec_now + 0.5 * dtec_dt_per_hr * 3)  [damped persistence baseline]"


def _get_json(url: str, timeout: float = 30.0) -> Any:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(ts: str) -> datetime:
    ts = ts.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def extract_observation(geojson: dict[str, Any], time_tag: str, source_url: str) -> dict[str, Any]:
    """Montpellier cell TEC (exact or nearest cell, coordinates logged) + global grid summary."""
    best = None
    for feat in geojson.get("features", []):
        coords = (feat.get("geometry") or {}).get("coordinates")
        tec = (feat.get("properties") or {}).get("tec")
        if not coords or not isinstance(tec, (int, float)) or not math.isfinite(tec):
            continue
        lon, lat = float(coords[0]), float(coords[1])
        d = math.hypot(lon - TARGET_LON, lat - TARGET_LAT)
        if best is None or d < best[0]:
            best = (d, lon, lat, float(tec))
    if best is None:
        raise ValueError("No valid TEC cell in GloTEC grid")
    stats = compute_glotec_stats(geojson, time_tag=time_tag, source_url=source_url)
    return {
        "observed_utc": _iso(_parse(time_tag)),
        "source_url": source_url,
        "cell_requested": [TARGET_LON, TARGET_LAT],
        "cell_used": [best[1], best[2]],
        "cell_exact": best[0] < 1e-9,
        "tec_tecu": round(best[3], 4),
        "global": {
            "mean_tecu": stats.mean_tecu,
            "p95_tecu": stats.p95_tecu,
            "max_tecu": stats.max_tecu,
            "valid_points": stats.valid_points,
        },
    }


def fetch_observation() -> dict[str, Any]:
    latest = fetch_glotec_index()[-1]
    rel = latest["url"]
    url = rel if rel.startswith("http") else f"{NOAA_BASE_URL}{rel}"
    return extract_observation(_get_json(url), str(latest["time_tag"]), url)


def parse_kp(data: Any) -> dict[str, Any] | None:
    """Latest Kp from NOAA JSON (list of dicts with time_tag/Kp; legacy list-of-lists also handled)."""
    if not isinstance(data, list) or not data:
        return None
    rows = data
    if isinstance(data[0], list):
        header = data[0]
        rows = [dict(zip(header, r)) for r in data[1:]]
    for row in reversed(rows):
        kp = row.get("Kp", row.get("kp"))
        try:
            kp = float(kp)
        except (TypeError, ValueError):
            continue
        return {"kp_index": kp, "kp_time_tag": str(row.get("time_tag")), "kp_source": KP_URL}
    return None


def fetch_kp() -> dict[str, Any] | None:
    try:
        return parse_kp(_get_json(KP_URL, timeout=20.0))
    except Exception:  # noqa: BLE001 - graceful fallback to null
        return None


def risk_level(kp: float | None, dtec_dt: float) -> str:
    a = abs(dtec_dt)
    k = kp if kp is not None else -1.0
    if k >= 7 or a >= 3.0:
        return "HIGH"
    if k >= 5 or a >= 1.5:
        return "ELEVATED"
    if k >= 4 or a >= 0.75:
        return "MODERATE"
    return "LOW"


def entry_hash(entry: dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "entry_hash"}
    canon = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def entry_id_for(entry: dict[str, Any]) -> str:
    """Filesystem-safe deterministic entry identifier for .tsr proof filenames."""
    etype = entry.get("type")
    pid = str(entry.get("prediction_id") or "")
    if etype == "prediction" and pid:
        return pid.replace(":", "")
    if etype == "verification" and pid:
        return f"V-{pid}".replace(":", "")
    return str(entry.get("entry_hash") or "entry")[:16]


def read_ledger(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def read_tsa_index(path: str | None) -> list[dict[str, Any]]:
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def verify_chain(ledger_path: str) -> tuple[bool, int, str, list[str]]:
    """Return (is_valid, count, head_hash, errors) for the append-only hash-chained ledger."""
    errors: list[str] = []
    prev = GENESIS_HASH
    count = 0
    if not os.path.exists(ledger_path):
        return True, 0, GENESIS_HASH, []
    with open(ledger_path, encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            if not line.strip():
                continue
            count += 1
            try:
                e = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {i}: invalid JSON ({exc.msg})")
                prev = "?"
                continue
            if e.get("prev_hash") != prev:
                errors.append(f"line {i}: prev_hash mismatch")
            h = entry_hash(e)
            if e.get("entry_hash") != h:
                errors.append(f"line {i}: entry_hash mismatch")
            prev = e.get("entry_hash", "?")
    return (not errors), count, prev, errors


def verify_tsa_index(
    ledger_path: str,
    tsa_index_path: str,
    tsa_dir: str | None = None,
) -> tuple[bool, int, list[str]]:
    """Verify every RFC 3161 .tsr proof in tsa_index_path against ledger_path entry_hashes."""
    errors: list[str] = []
    if not os.path.exists(tsa_index_path):
        return True, 0, []

    ledger_hashes = {e["entry_hash"]: e for e in read_ledger(ledger_path) if "entry_hash" in e}
    verified = 0
    with open(tsa_index_path, encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"tsa index line {i}: invalid JSON ({exc.msg})")
                continue

            if rec.get("status") != "granted":
                errors.append(f"tsa index line {i}: non-granted status {rec.get('status')!r}")
                continue

            ehash = rec.get("entry_hash", "")
            if ehash not in ledger_hashes:
                errors.append(f"tsa index line {i}: entry_hash {ehash!r} not found in ledger")
                continue

            raw_tsr_path = rec.get("tsr_path", "")
            tsr_path = Path(raw_tsr_path)
            if not tsr_path.exists() and tsa_dir:
                alt = Path(tsa_dir) / Path(raw_tsr_path).name
                if alt.exists():
                    tsr_path = alt

            ok, info = verify_rfc3161_token(tsr_path, ehash)
            if not ok:
                errors.append(
                    f"tsa index line {i} ({rec.get('entry_id', ehash[:12])}): "
                    f"{'; '.join(info.get('errors', ['invalid']))}"
                )
                continue

            recorded_sha = rec.get("tsr_sha256")
            if recorded_sha and info.get("tsr_sha256") != recorded_sha:
                errors.append(
                    f"tsa index line {i} ({rec.get('entry_id', ehash[:12])}): tsr_sha256 mismatch"
                )
                continue

            verified += 1

    return (not errors), verified, errors


def _append(entries: list[dict[str, Any]], new: list[dict[str, Any]], record: dict[str, Any]) -> dict[str, Any]:
    prev = (new or entries)[-1]["entry_hash"] if (new or entries) else GENESIS_HASH
    record["prev_hash"] = prev
    record["entry_hash"] = entry_hash(record)
    new.append(record)
    return record


def _anchor_entries(
    targets: list[dict[str, Any]],
    tsa_dir: str,
    tsa_index_path: str,
    now_utc: str,
    request_tsa_fn: Callable[..., dict[str, Any]],
) -> tuple[list[dict[str, Any]], str]:
    """Anchor unanchored ledger entries via RFC 3161 TSA; fail-open on transient network outages."""
    existing = read_tsa_index(tsa_index_path)
    anchored_hashes = {r["entry_hash"] for r in existing if r.get("status") == "granted"}

    dedup_targets: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in targets:
        h = entry["entry_hash"]
        if h in anchored_hashes or h in seen:
            continue
        seen.add(h)
        dedup_targets.append(entry)

    if not dedup_targets:
        return [], ("granted" if anchored_hashes else "none")

    os.makedirs(tsa_dir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(tsa_index_path)), exist_ok=True)

    proofs: list[dict[str, Any]] = []
    had_failure = False
    for entry in dedup_targets:
        eid = entry_id_for(entry)
        tsr_path = Path(tsa_dir) / f"{eid}.tsr"
        try:
            res = request_tsa_fn(entry["entry_hash"], tsr_path)
            record = {
                "entry_id": eid,
                "entry_type": entry.get("type"),
                "prediction_id": entry.get("prediction_id"),
                "entry_hash": entry["entry_hash"],
                "provider": res["provider"],
                "tsa_url": res["tsa_url"],
                "tsr_path": str(tsr_path).replace("\\", "/"),
                "tsr_sha256": res["tsr_sha256"],
                "tsa_gen_time_utc": res["tsa_gen_time_utc"],
                "status": "granted",
                "anchored_utc": now_utc,
            }
            with open(tsa_index_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")
            proofs.append(record)
        except Exception as exc:  # noqa: BLE001 - fail-open on external TSA network blip
            had_failure = True
            logger.warning("RFC 3161 TSA anchoring unavailable for %s: %s", eid, exc)

    tsa_status = "unavailable" if had_failure else "granted"
    return proofs, tsa_status


def run_cycle(
    ledger_path: str,
    status_path: str,
    *,
    fetch_obs: Callable[[], dict[str, Any]] = fetch_observation,
    fetch_kp_fn: Callable[[], dict[str, Any] | None] = fetch_kp,
    now: datetime | None = None,
    tsa_dir: str | None = None,
    tsa_index_path: str | None = None,
    enable_tsa: bool = False,
    request_tsa_fn: Callable[..., dict[str, Any]] = request_rfc3161_timestamp,
) -> dict[str, Any]:
    ok, _, _, errs = verify_chain(ledger_path)
    if not ok:
        raise RuntimeError("Ledger chain invalid, refusing to append: " + "; ".join(errs[:3]))
    entries = read_ledger(ledger_path)
    now_utc = _iso(now or datetime.now(timezone.utc))
    obs = fetch_obs()
    kp = fetch_kp_fn()
    obs_dt = _parse(obs["observed_utc"])
    new: list[dict[str, Any]] = []

    # 1. auto-score due predictions
    scored = {e["prediction_id"] for e in entries if e.get("type") == "verification"}
    for e in entries:
        if e.get("type") != "prediction" or e["prediction_id"] in scored:
            continue
        if _parse(e["target_utc"]) <= obs_dt:
            pred = e["predicted_tec_tecu"]
            signed = round(obs["tec_tecu"] - pred, 4)
            _append(entries, new, {
                "type": "verification",
                "prediction_id": e["prediction_id"],
                "prediction_hash": e["entry_hash"],
                "target_utc": e["target_utc"],
                "observed_utc": obs["observed_utc"],
                "lag_minutes": round((obs_dt - _parse(e["target_utc"])).total_seconds() / 60, 1),
                "observed_tec_tecu": obs["tec_tecu"],
                "predicted_tec_tecu": pred,
                "signed_error_tecu": signed,
                "abs_error_tecu": round(abs(signed), 4),
                "within_band": abs(signed) <= e["uncertainty_band_tecu"],
                "recorded_utc": now_utc,
            })

    # 2. slope from the most recent prior observation (stored in prediction records)
    prior = [e for e in entries if e.get("type") == "prediction" and _parse(e["issued_from_observation_utc"]) < obs_dt]
    if prior:
        p = prior[-1]
        hours = (obs_dt - _parse(p["issued_from_observation_utc"])).total_seconds() / 3600.0
        slope = round((obs["tec_tecu"] - p["observed_tec_tecu"]) / hours, 4)
        slope_basis = {"bootstrap": False, "prev_observation_utc": p["issued_from_observation_utc"], "hours": round(hours, 3)}
    else:
        slope, slope_basis = 0.0, {"bootstrap": True, "note": "no prior observation; dTEC/dt set to 0.0"}

    # 3. new prediction (skip if this observation already produced one)
    already = any(e.get("type") == "prediction" and e["issued_from_observation_utc"] == obs["observed_utc"] for e in entries)
    pred_rec = None
    if not already:
        kp_val = kp["kp_index"] if kp else None
        n = sum(1 for e in entries if e.get("type") == "prediction") + 1
        pred_rec = _append(entries, new, {
            "type": "prediction",
            "prediction_id": f"P{n:05d}-{obs['observed_utc']}",
            "cycle": n,
            "issued_utc": now_utc,
            "issued_from_observation_utc": obs["observed_utc"],
            "target_utc": _iso(obs_dt + timedelta(hours=HORIZON_H)),
            "cell_used": obs["cell_used"],
            "observed_tec_tecu": obs["tec_tecu"],
            "predicted_tec_tecu": round(max(0.0, obs["tec_tecu"] + DAMPING * slope * HORIZON_H), 4),
            "uncertainty_band_tecu": UNCERTAINTY_BAND_TECU,
            "dtec_dt_per_hr": slope,
            "slope_basis": slope_basis,
            "kp_index": kp_val,
            "kp_time_tag": kp["kp_time_tag"] if kp else None,
            "gnss_rtk_risk_level": risk_level(kp_val, slope),
            "global": obs["global"],
            "source_url": obs["source_url"],
            "model": FORMULA,
        })

    if new:
        os.makedirs(os.path.dirname(os.path.abspath(ledger_path)), exist_ok=True)
        with open(ledger_path, "a", encoding="utf-8") as fh:
            for r in new:
                fh.write(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n")

    # 4. RFC 3161 external TSA anchoring (existing unanchored head + all newly appended entries)
    tsa_proofs: list[dict[str, Any]] = []
    tsa_status = "disabled"
    if enable_tsa and tsa_dir and tsa_index_path:
        targets: list[dict[str, Any]] = []
        if entries:
            targets.append(entries[-1])
        targets.extend(new)
        tsa_proofs, tsa_status = _anchor_entries(targets, tsa_dir, tsa_index_path, now_utc, request_tsa_fn)

    status = build_status(
        ledger_path,
        obs,
        kp,
        now_utc,
        tsa_index_path=tsa_index_path if enable_tsa else None,
        tsa_status=tsa_status,
    )
    os.makedirs(os.path.dirname(os.path.abspath(status_path)), exist_ok=True)
    with open(status_path, "w", encoding="utf-8") as fh:
        json.dump(status, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return {"appended": new, "status": status, "new_prediction": pred_rec, "tsa_proofs": tsa_proofs, "tsa_status": tsa_status}


def build_status(
    ledger_path: str,
    obs: dict[str, Any],
    kp: dict[str, Any] | None,
    now_utc: str,
    *,
    tsa_index_path: str | None = None,
    tsa_status: str = "disabled",
) -> dict[str, Any]:
    entries = read_ledger(ledger_path)
    preds = [e for e in entries if e.get("type") == "prediction"]
    vers = [e for e in entries if e.get("type") == "verification"]
    ok, count, head, _ = verify_chain(ledger_path)
    last = preds[-1] if preds else None

    ledger_hashes = {e["entry_hash"] for e in entries if "entry_hash" in e}
    tsa_records = [
        r for r in read_tsa_index(tsa_index_path)
        if r.get("status") == "granted" and r.get("entry_hash") in ledger_hashes
    ]
    tsa_anchored_count = len({r["entry_hash"] for r in tsa_records})
    latest_tsa_proof = tsa_records[-1] if tsa_records else None

    return {
        "system": "SYNTROP live oracle",
        "updated_utc": now_utc,
        "latest_observation": {**obs, **({"kp": kp} if kp else {"kp": None})},
        "latest_prediction": last,
        "latest_tsa_proof": latest_tsa_proof,
        "tsa_anchored_count": tsa_anchored_count,
        "tsa_status": tsa_status,
        "rolling_metrics": {
            "total_predictions": len(preds),
            "verified_count": len(vers),
            "rolling_mae_tecu": round(sum(v["abs_error_tecu"] for v in vers) / len(vers), 4) if vers else None,
            "band_hit_rate": round(sum(1 for v in vers if v["within_band"]) / len(vers), 4) if vers else None,
            "chain_valid": ok,
            "ledger_entries": count,
            "chain_head_hash": head,
            "tsa_anchored_count": tsa_anchored_count,
        },
        "gnss_rtk_risk_level": last["gnss_rtk_risk_level"] if last else None,
        "honesty": "Baseline damped-persistence forecast; risk levels are heuristic thresholds. Metrics are computed only from verified ledger entries.",
    }
