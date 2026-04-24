"""Configuration objects shared across the NeuroSanket pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class ChannelConfig:
    """Column hints for loading mixed-modality EEG tables."""

    timestamp_column: str | None = None
    eeg_columns: tuple[str, ...] = ()
    accelerometer_columns: tuple[str, ...] = ()
    ppg_columns: tuple[str, ...] = ()
    left_frontal_channel: str | None = None
    right_frontal_channel: str | None = None


@dataclass(slots=True)
class PreprocessingConfig:
    """EEG preprocessing parameters."""

    sampling_rate: float | None = None
    lowcut_hz: float = 0.5
    highcut_hz: float = 45.0
    notch_hz: float = 50.0
    notch_bandwidth_hz: float = 1.0
    zscore_clip_threshold: float = 3.5
    accelerometer_motion_z: float = 2.5
    ppg_noise_z: float = 2.5
    flatline_std_threshold: float = 1e-4
    artifact_window_seconds: float = 0.5


@dataclass(slots=True)
class WindowingConfig:
    """Window creation parameters."""

    window_seconds: float = 10.0
    overlap_ratio: float = 0.5
    save_windows: bool = True


@dataclass(slots=True)
class ModelConfig:
    """Model and scoring parameters."""

    autoencoder_threshold: float = 0.55
    classifier_threshold: float = 0.60
    anomaly_threshold: float = 0.65
    bootstrap_clean_windows: int = 12
    autoencoder_weights: Path | None = None
    classifier_weights: Path | None = None


@dataclass(slots=True)
class AlertConfig:
    """Alert generation parameters."""

    enabled: bool = True
    anomaly_threshold: float = 0.65
    max_alerts: int = 50


@dataclass(slots=True)
class VisualizationConfig:
    """Dashboard serialization limits."""

    max_signal_points: int = 600
    max_channels: int = 4


@dataclass(slots=True)
class RealtimeConfig:
    """Real-time simulation settings."""

    chunk_seconds: float = 1.0
    emit_every_seconds: float = 5.0
    warmup_seconds: float = 10.0


@dataclass(slots=True)
class AnalysisConfig:
    """Top-level pipeline configuration."""

    channels: ChannelConfig = field(default_factory=ChannelConfig)
    preprocessing: PreprocessingConfig = field(default_factory=PreprocessingConfig)
    windowing: WindowingConfig = field(default_factory=WindowingConfig)
    models: ModelConfig = field(default_factory=ModelConfig)
    alerts: AlertConfig = field(default_factory=AlertConfig)
    visualization: VisualizationConfig = field(default_factory=VisualizationConfig)
    realtime: RealtimeConfig = field(default_factory=RealtimeConfig)
    persist_outputs: bool = True
