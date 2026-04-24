"""NeuroSanket package for real-time EEG anomaly detection."""

from .pipeline import run_batch_analysis, run_realtime_simulation

__all__ = ["run_batch_analysis", "run_realtime_simulation"]
