"""Data containers used across the NeuroSanket pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


ArrayLike = np.ndarray


@dataclass(slots=True)
class EEGRecord:
    """Normalized representation of a loaded EEG recording."""

    source_path: Path
    sampling_rate: float
    timestamps: ArrayLike
    eeg: ArrayLike
    channel_names: list[str]
    accelerometer: ArrayLike | None = None
    accelerometer_names: list[str] = field(default_factory=list)
    ppg: ArrayLike | None = None
    ppg_names: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PreprocessedEEG:
    """Cleaned EEG and artifact metadata."""

    source_path: Path
    sampling_rate: float
    timestamps: ArrayLike
    raw_eeg: ArrayLike
    clean_eeg: ArrayLike
    artifact_mask: ArrayLike
    artifact_reasons: dict[str, ArrayLike]
    channel_names: list[str]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class WindowBatch:
    """Windowed EEG tensor and metadata."""

    source_path: Path
    sampling_rate: float
    windows: ArrayLike
    start_times: ArrayLike
    end_times: ArrayLike
    artifact_fraction: ArrayLike
    channel_names: list[str]
    padding_applied: ArrayLike


@dataclass(slots=True)
class FeatureBundle:
    """Per-window engineered features."""

    frame: pd.DataFrame
    baseline: dict[str, float]


@dataclass(slots=True)
class InferenceResult:
    """Model scores for each EEG window."""

    reconstruction_error: ArrayLike
    abnormal_probability: ArrayLike
    anomaly_score: ArrayLike
    classification: list[str]
    confidence: ArrayLike
    baseline_reconstruction_error: float
    feature_reference: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class AlertPayload:
    """Alert object emitted by the anomaly pipeline."""

    timestamp: str
    anomaly_score: float
    classification: str
    confidence: float
    explanation: dict[str, str]
    window_start: float
    window_end: float


@dataclass(slots=True)
class VisualizationBundle:
    """Chart-friendly payload for the demo dashboard."""

    summary: dict[str, Any]
    charts: dict[str, Any]
    alerts: list[dict[str, Any]]
    features: list[dict[str, Any]]
    artifacts: dict[str, str]
