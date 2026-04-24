"""Prepare dashboard-friendly JSON payloads."""

from __future__ import annotations

from typing import Any

import numpy as np

from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.types import (
    FeatureBundle,
    InferenceResult,
    PreprocessedEEG,
    VisualizationBundle,
    WindowBatch,
)


def _evenly_spaced_indices(length: int, limit: int) -> np.ndarray:
    if length <= limit:
        return np.arange(length, dtype=int)
    return np.linspace(0, length - 1, limit, dtype=int)


def _signal_chart(timestamps: np.ndarray, signal: np.ndarray, channel_names: list[str], config: AnalysisConfig) -> dict[str, Any]:
    indices = _evenly_spaced_indices(len(timestamps), config.visualization.max_signal_points)
    selected_signal = signal[indices]
    selected_time = timestamps[indices]
    series = []
    for channel_index, channel_name in enumerate(channel_names[: config.visualization.max_channels]):
        series.append(
            {
                "name": channel_name,
                "values": selected_signal[:, channel_index].round(5).tolist(),
            }
        )
    return {"timestamps": selected_time.round(5).tolist(), "series": series}


def build_visualization_bundle(
    preprocessed: PreprocessedEEG,
    windows: WindowBatch,
    features: FeatureBundle,
    inference: InferenceResult,
    alerts: list[dict[str, Any]],
    persisted_artifacts: dict[str, str],
    config: AnalysisConfig,
) -> VisualizationBundle:
    """Build a compact payload for the web dashboard."""

    abnormal_windows = [
        {
            "window_id": int(index),
            "start": float(windows.start_times[index]),
            "end": float(windows.end_times[index]),
            "score": float(inference.anomaly_score[index]),
        }
        for index, label in enumerate(inference.classification)
        if label == "abnormal"
    ]

    summary = {
        "source_path": str(preprocessed.source_path),
        "sampling_rate": preprocessed.sampling_rate,
        "channels": preprocessed.channel_names,
        "total_samples": int(preprocessed.clean_eeg.shape[0]),
        "total_windows": int(len(windows.windows)),
        "abnormal_windows": int(len(abnormal_windows)),
        "mean_reconstruction_error": float(np.mean(inference.reconstruction_error)),
        "max_anomaly_score": float(np.max(inference.anomaly_score)),
        "signal_quality": float(preprocessed.metadata.get("signal_quality", 1.0)),
    }

    charts = {
        "raw_eeg": _signal_chart(preprocessed.timestamps, preprocessed.raw_eeg, preprocessed.channel_names, config),
        "clean_eeg": _signal_chart(preprocessed.timestamps, preprocessed.clean_eeg, preprocessed.channel_names, config),
        "reconstruction_error": {
            "timestamps": windows.end_times.round(5).tolist(),
            "values": inference.reconstruction_error.round(6).tolist(),
            "baseline": round(inference.baseline_reconstruction_error, 6),
        },
        "anomaly_score": {
            "timestamps": windows.end_times.round(5).tolist(),
            "values": inference.anomaly_score.round(6).tolist(),
            "threshold": config.models.anomaly_threshold,
            "abnormal_windows": abnormal_windows,
        },
    }

    feature_records = features.frame.copy()
    numeric_columns = feature_records.select_dtypes(include=["number"]).columns
    feature_records[numeric_columns] = feature_records[numeric_columns].round(6)

    return VisualizationBundle(
        summary=summary,
        charts=charts,
        alerts=alerts,
        features=feature_records.to_dict(orient="records"),
        artifacts=persisted_artifacts,
    )
