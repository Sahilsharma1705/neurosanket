"""Rolling-window EEG analysis for live or simulated streams."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from NeuroSanket.alerts import generate_alerts
from NeuroSanket.feature_engineering import extract_feature_bundle
from NeuroSanket.models import NeuroSanketModelPipeline
from NeuroSanket.preprocessing import create_windows, preprocess_record
from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.io import load_eeg_record
from NeuroSanket.utils.types import EEGRecord, FeatureBundle, WindowBatch


def _window_batch_from_history(history: list[np.ndarray], metadata: WindowBatch) -> WindowBatch:
    return WindowBatch(
        source_path=metadata.source_path,
        sampling_rate=metadata.sampling_rate,
        windows=np.stack(history, axis=0),
        start_times=metadata.start_times[: len(history)],
        end_times=metadata.end_times[: len(history)],
        artifact_fraction=metadata.artifact_fraction[: len(history)],
        channel_names=metadata.channel_names,
        padding_applied=metadata.padding_applied[: len(history)],
    )


def _feature_bundle_from_frames(frames: list[pd.DataFrame], reference: dict[str, float]) -> FeatureBundle:
    return FeatureBundle(frame=pd.concat(frames, ignore_index=True), baseline=reference)


def _slice_record(record: EEGRecord, start: int, end: int) -> EEGRecord:
    kwargs: dict[str, Any] = {
        "source_path": record.source_path,
        "sampling_rate": record.sampling_rate,
        "timestamps": record.timestamps[start:end],
        "eeg": record.eeg[start:end],
        "channel_names": record.channel_names,
        "metadata": record.metadata,
        "accelerometer_names": record.accelerometer_names,
        "ppg_names": record.ppg_names,
    }
    if record.accelerometer is not None:
        kwargs["accelerometer"] = record.accelerometer[start:end]
    if record.ppg is not None:
        kwargs["ppg"] = record.ppg[start:end]
    return EEGRecord(**kwargs)


def run_realtime_pipeline(source_path: str | Path, config: AnalysisConfig | None = None) -> dict[str, Any]:
    """Simulate a real-time stream from a stored EEG file."""

    analysis_config = config or AnalysisConfig()
    record = load_eeg_record(source_path, analysis_config)

    window_samples = max(1, int(round(record.sampling_rate * analysis_config.windowing.window_seconds)))
    chunk_samples = max(1, int(round(record.sampling_rate * analysis_config.realtime.chunk_seconds)))
    emit_stride = max(1, int(round(record.sampling_rate * analysis_config.realtime.emit_every_seconds)))

    model_pipeline = NeuroSanketModelPipeline(analysis_config)
    bootstrap_windows: list[np.ndarray] = []
    bootstrap_frames: list[pd.DataFrame] = []
    bootstrap_reference: dict[str, float] | None = None
    timeline: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    last_emit_end = -1
    fitted = False
    last_batch: WindowBatch | None = None
    last_features: FeatureBundle | None = None

    for chunk_end in range(chunk_samples, len(record.eeg) + chunk_samples, chunk_samples):
        chunk_end = min(chunk_end, len(record.eeg))
        if chunk_end < window_samples or (chunk_end - last_emit_end) < emit_stride:
            continue
        last_emit_end = chunk_end
        chunk_start = max(0, chunk_end - window_samples)
        chunk_record = _slice_record(record, chunk_start, chunk_end)
        preprocessed = preprocess_record(chunk_record, analysis_config)
        window_batch = create_windows(preprocessed, analysis_config)
        feature_bundle = extract_feature_bundle(window_batch, analysis_config)

        last_window = window_batch.windows[-1]
        last_frame = feature_bundle.frame.tail(1).reset_index(drop=True)

        if bootstrap_reference is None:
            bootstrap_reference = feature_bundle.baseline

        if not fitted:
            bootstrap_windows.append(last_window)
            bootstrap_frames.append(last_frame)
            if len(bootstrap_windows) >= max(3, analysis_config.models.bootstrap_clean_windows // 2):
                history_batch = WindowBatch(
                    source_path=window_batch.source_path,
                    sampling_rate=window_batch.sampling_rate,
                    windows=np.stack(bootstrap_windows, axis=0),
                    start_times=window_batch.start_times[: len(bootstrap_windows)],
                    end_times=window_batch.end_times[: len(bootstrap_windows)],
                    artifact_fraction=np.full(len(bootstrap_windows), 0.0, dtype=float),
                    channel_names=window_batch.channel_names,
                    padding_applied=np.zeros(len(bootstrap_windows), dtype=bool),
                )
                history_features = _feature_bundle_from_frames(bootstrap_frames, bootstrap_reference)
                model_pipeline.fit(history_batch, history_features)
                fitted = True

        if not fitted:
            timeline.append(
                {
                    "timestamp": float(window_batch.end_times[-1]),
                    "status": "warming_up",
                    "anomaly_score": 0.0,
                    "classification": "normal",
                }
            )
            continue

        current_batch = WindowBatch(
            source_path=window_batch.source_path,
            sampling_rate=window_batch.sampling_rate,
            windows=last_window[np.newaxis, :, :],
            start_times=window_batch.start_times[-1:],
            end_times=window_batch.end_times[-1:],
            artifact_fraction=window_batch.artifact_fraction[-1:],
            channel_names=window_batch.channel_names,
            padding_applied=window_batch.padding_applied[-1:],
        )
        current_features = FeatureBundle(frame=last_frame, baseline=bootstrap_reference or feature_bundle.baseline)
        inference = model_pipeline.infer(current_batch, current_features)
        current_alerts = generate_alerts(current_batch, current_features, inference, analysis_config)
        alerts.extend(current_alerts)

        timeline.append(
            {
                "timestamp": float(current_batch.end_times[0]),
                "status": "streaming",
                "anomaly_score": float(inference.anomaly_score[0]),
                "classification": inference.classification[0],
                "confidence": float(inference.confidence[0]),
                "reconstruction_error": float(inference.reconstruction_error[0]),
            }
        )
        last_batch = current_batch
        last_features = current_features

    return {
        "source_path": str(record.source_path),
        "timeline": timeline,
        "alerts": alerts,
        "final_window": {
            "start": float(last_batch.start_times[0]) if last_batch is not None else None,
            "end": float(last_batch.end_times[0]) if last_batch is not None else None,
            "features": last_features.frame.to_dict(orient="records") if last_features is not None else [],
        },
    }
