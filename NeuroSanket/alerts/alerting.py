"""Human-readable alert payloads for detected EEG anomalies."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import numpy as np
import pandas as pd

from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.types import AlertPayload, FeatureBundle, InferenceResult, WindowBatch


def _format_band_power_change(row: pd.Series, reference: dict[str, float]) -> str:
    band_columns = [column for column in row.index if column.startswith("band_") and column.endswith("_mean")]
    if not band_columns:
        return "Band power baseline unavailable"
    deltas = {}
    for column in band_columns:
        baseline = reference.get(column, 0.0)
        current = float(row[column])
        if abs(baseline) < 1e-8:
            delta = current
        else:
            delta = (current - baseline) / abs(baseline)
        deltas[column] = delta
    dominant_column = max(deltas, key=lambda column: abs(deltas[column]))
    dominant_delta = deltas[dominant_column] * 100.0
    band_name = dominant_column.replace("band_", "").replace("_mean", "").title()
    direction = "up" if dominant_delta >= 0 else "down"
    return f"{band_name} power {direction} {abs(dominant_delta):.1f}% vs baseline"


def _format_faa(row: pd.Series, reference: dict[str, float]) -> str:
    baseline = float(reference.get("faa", 0.0))
    delta = float(row["faa"]) - baseline
    if abs(delta) < 0.05:
        return "FAA stable"
    direction = "right-dominant" if delta > 0 else "left-dominant"
    return f"FAA shifted {direction} by {abs(delta):.3f}"


def _format_signal_quality(row: pd.Series) -> str:
    artifact_fraction = float(row["artifact_fraction"])
    signal_quality = float(row["signal_quality"])
    if artifact_fraction >= 0.5:
        return f"Poor ({signal_quality:.0%} clean signal)"
    if artifact_fraction >= 0.2:
        return f"Moderate ({signal_quality:.0%} clean signal)"
    return f"Good ({signal_quality:.0%} clean signal)"


def generate_alerts(
    windows: WindowBatch,
    features: FeatureBundle,
    inference: InferenceResult,
    config: AnalysisConfig,
) -> list[dict[str, Any]]:
    """Build alert payloads when anomaly score crosses the configured threshold."""

    if not config.alerts.enabled:
        return []

    threshold = config.alerts.anomaly_threshold
    alerts: list[dict[str, Any]] = []
    feature_frame = features.frame.reset_index(drop=True)

    for window_index, row in feature_frame.iterrows():
        score = float(inference.anomaly_score[window_index])
        if score < threshold:
            continue
        alert = AlertPayload(
            timestamp=f"T+{row['window_end']:.2f}s",
            anomaly_score=score,
            classification=inference.classification[window_index],
            confidence=float(inference.confidence[window_index]),
            explanation={
                "band_power_change": _format_band_power_change(row, features.baseline),
                "FAA": _format_faa(row, features.baseline),
                "signal_quality": _format_signal_quality(row),
            },
            window_start=float(windows.start_times[window_index]),
            window_end=float(windows.end_times[window_index]),
        )
        alerts.append(asdict(alert))
        if len(alerts) >= config.alerts.max_alerts:
            break

    return alerts
