"""Fetch and analyze live NOAA SWPC GloTEC 2D URT GeoJSON ionosphere grids."""

from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import dataclass
from typing import Any

NOAA_BASE_URL = "https://services.swpc.noaa.gov"
GLOTEC_INDEX_URL = f"{NOAA_BASE_URL}/products/glotec/geojson_2d_urt.json"


@dataclass(frozen=True)
class GloTecStats:
    time_tag: str
    source_url: str
    total_features: int
    valid_points: int
    min_tecu: float
    mean_tecu: float
    median_tecu: float
    p95_tecu: float
    max_tecu: float
    lat_bounds: tuple[float, float] | None = None
    lon_bounds: tuple[float, float] | None = None


@dataclass(frozen=True)
class PredictionComparison:
    observed_tecu: float
    predicted_tecu: float
    sigma_tecu: float
    error_tecu: float
    abs_error_tecu: float
    z_score: float
    within_1sigma: bool
    within_2sigma: bool


def _percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        raise ValueError("Cannot compute percentile of empty sequence")
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * (p / 100.0)
    low = math.floor(k)
    high = math.ceil(k)
    if low == high:
        return sorted_values[int(k)]
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (k - low)


def compute_glotec_stats(
    geojson: dict[str, Any],
    *,
    time_tag: str,
    source_url: str,
    lat_bounds: tuple[float, float] | None = None,
    lon_bounds: tuple[float, float] | None = None,
) -> GloTecStats:
    """Compute global or regional TEC statistics from a NOAA SWPC GloTEC GeoJSON FeatureCollection."""
    features = geojson.get("features")
    if not isinstance(features, list):
        raise ValueError("Invalid GloTEC GeoJSON: missing 'features' list")

    values: list[float] = []
    for feat in features:
        if not isinstance(feat, dict):
            continue
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates")
        props = feat.get("properties") or {}
        tec = props.get("tec")
        if tec is None or not isinstance(tec, (int, float)) or not math.isfinite(tec):
            continue
        if (lat_bounds is not None or lon_bounds is not None) and (
            not isinstance(coords, list) or len(coords) < 2
        ):
            continue
        if isinstance(coords, list) and len(coords) >= 2:
            lon, lat = float(coords[0]), float(coords[1])
            if lat_bounds is not None and not (lat_bounds[0] <= lat <= lat_bounds[1]):
                continue
            if lon_bounds is not None and not (lon_bounds[0] <= lon <= lon_bounds[1]):
                continue
        values.append(float(tec))

    if not values:
        raise ValueError("No valid TEC points found for the requested filter")

    values.sort()
    mean_val = sum(values) / len(values)
    return GloTecStats(
        time_tag=time_tag,
        source_url=source_url,
        total_features=len(features),
        valid_points=len(values),
        min_tecu=round(values[0], 4),
        mean_tecu=round(mean_val, 4),
        median_tecu=round(_percentile(values, 50.0), 4),
        p95_tecu=round(_percentile(values, 95.0), 4),
        max_tecu=round(values[-1], 4),
        lat_bounds=lat_bounds,
        lon_bounds=lon_bounds,
    )


def compare_prediction(
    observed_tecu: float,
    predicted_tecu: float,
    sigma_tecu: float,
) -> PredictionComparison:
    """Compare an observed TEC value against a predicted TEC value and uncertainty band."""
    if sigma_tecu <= 0:
        raise ValueError("sigma_tecu must be strictly positive")
    error = observed_tecu - predicted_tecu
    abs_err = abs(error)
    z = abs_err / sigma_tecu
    return PredictionComparison(
        observed_tecu=round(observed_tecu, 4),
        predicted_tecu=round(predicted_tecu, 4),
        sigma_tecu=round(sigma_tecu, 4),
        error_tecu=round(error, 4),
        abs_error_tecu=round(abs_err, 4),
        z_score=round(z, 4),
        within_1sigma=abs_err <= sigma_tecu,
        within_2sigma=abs_err <= 2.0 * sigma_tecu,
    )


def fetch_glotec_index(index_url: str = GLOTEC_INDEX_URL, timeout: float = 20.0) -> list[dict[str, str]]:
    """Fetch the NOAA SWPC GloTEC 2D URT JSON index."""
    req = urllib.request.Request(
        index_url,
        headers={"User-Agent": "syntrop-cli/0.1.0 (+https://github.com/haynbroit-alt/syntrop)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("NOAA GloTEC index is empty or malformed")
    return data


def fetch_latest_glotec(
    *,
    index_url: str = GLOTEC_INDEX_URL,
    lat_bounds: tuple[float, float] | None = None,
    lon_bounds: tuple[float, float] | None = None,
    timeout: float = 30.0,
) -> GloTecStats:
    """Fetch the latest NOAA SWPC GloTEC GeoJSON file and compute TEC statistics."""
    index = fetch_glotec_index(index_url=index_url, timeout=timeout)
    latest = index[-1]
    rel_url = latest["url"]
    full_url = rel_url if rel_url.startswith("http") else f"{NOAA_BASE_URL}{rel_url}"
    req = urllib.request.Request(
        full_url,
        headers={"User-Agent": "syntrop-cli/0.1.0 (+https://github.com/haynbroit-alt/syntrop)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        geojson = json.loads(resp.read().decode("utf-8"))
    return compute_glotec_stats(
        geojson,
        time_tag=str(latest["time_tag"]),
        source_url=full_url,
        lat_bounds=lat_bounds,
        lon_bounds=lon_bounds,
    )
