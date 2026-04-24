"""End-to-end NeuroSanket analysis orchestration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from NeuroSanket.alerts import generate_alerts
from NeuroSanket.feature_engineering import extract_feature_bundle
from NeuroSanket.models import NeuroSanketModelPipeline
from NeuroSanket.preprocessing import create_windows, persist_windows, preprocess_record
from NeuroSanket.realtime import run_realtime_pipeline
from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.io import (
    load_eeg_record,
    persist_alerts,
    persist_feature_bundle,
    persist_preprocessed_signal,
)
from NeuroSanket.utils.paths import ensure_runtime_directories
from NeuroSanket.visualization import build_visualization_bundle


def run_batch_analysis(source_path: str | Path, config: AnalysisConfig | None = None) -> dict[str, Any]:
    """Run the full batch EEG anomaly pipeline on a stored recording."""

    analysis_config = config or AnalysisConfig()
    ensure_runtime_directories()

    record = load_eeg_record(source_path, analysis_config)
    preprocessed = preprocess_record(record, analysis_config)
    windows = create_windows(preprocessed, analysis_config)
    features = extract_feature_bundle(windows, analysis_config)

    model_pipeline = NeuroSanketModelPipeline(analysis_config)
    model_pipeline.fit(windows, features)
    inference = model_pipeline.infer(windows, features)
    alerts = generate_alerts(windows, features, inference, analysis_config)

    persisted: dict[str, str] = {}
    if analysis_config.persist_outputs:
        persisted.update(persist_preprocessed_signal(preprocessed))
        persisted.update(persist_windows(windows))
        persisted["features"] = persist_feature_bundle(record.source_path, features)
        persisted["alerts"] = persist_alerts(record.source_path, alerts)

    visualization = build_visualization_bundle(
        preprocessed,
        windows,
        features,
        inference,
        alerts,
        persisted_artifacts=persisted,
        config=analysis_config,
    )

    return {
        "record": record,
        "preprocessed": preprocessed,
        "windows": windows,
        "features": features,
        "inference": inference,
        "alerts": alerts,
        "artifacts": persisted,
        "visualization": visualization,
    }


def run_realtime_simulation(source_path: str | Path, config: AnalysisConfig | None = None) -> dict[str, Any]:
    """Public helper for real-time simulation mode."""

    return run_realtime_pipeline(source_path, config=config)
