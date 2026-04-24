"""Window generation and persistence for EEG tensors."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.paths import WINDOWS_DIR, ensure_runtime_directories
from NeuroSanket.utils.types import PreprocessedEEG, WindowBatch


def create_windows(signal: PreprocessedEEG, config: AnalysisConfig) -> WindowBatch:
    """Split EEG into fixed-length overlapping windows."""

    window_samples = max(1, int(round(signal.sampling_rate * config.windowing.window_seconds)))
    step_samples = max(1, int(round(window_samples * (1.0 - config.windowing.overlap_ratio))))

    total_samples = signal.clean_eeg.shape[0]
    if total_samples == 0:
        raise ValueError("No EEG samples available after preprocessing.")

    starts = list(range(0, max(1, total_samples - window_samples + 1), step_samples))
    if not starts or starts[-1] + window_samples < total_samples:
        starts.append(max(0, total_samples - window_samples))
    starts = sorted(set(starts))

    windows: list[np.ndarray] = []
    start_times: list[float] = []
    end_times: list[float] = []
    artifact_fraction: list[float] = []
    padding_applied: list[bool] = []

    for start in starts:
        end = start + window_samples
        window = signal.clean_eeg[start:min(end, total_samples)]
        artifact_slice = signal.artifact_mask[start:min(end, total_samples)]
        padded = False
        if window.shape[0] < window_samples:
            pad_count = window_samples - window.shape[0]
            pad_values = np.repeat(window[-1:, :], pad_count, axis=0)
            window = np.vstack([window, pad_values])
            artifact_slice = np.concatenate([artifact_slice, np.ones(pad_count, dtype=bool)])
            padded = True
        windows.append(window)
        start_times.append(float(signal.timestamps[start]))
        end_times.append(float(signal.timestamps[min(total_samples - 1, end - 1)]))
        artifact_fraction.append(float(np.mean(artifact_slice)))
        padding_applied.append(padded)

    return WindowBatch(
        source_path=signal.source_path,
        sampling_rate=signal.sampling_rate,
        windows=np.stack(windows, axis=0),
        start_times=np.asarray(start_times, dtype=float),
        end_times=np.asarray(end_times, dtype=float),
        artifact_fraction=np.asarray(artifact_fraction, dtype=float),
        channel_names=signal.channel_names,
        padding_applied=np.asarray(padding_applied, dtype=bool),
    )


def persist_windows(batch: WindowBatch) -> dict[str, str]:
    """Save windows as both NPY and CSV for auditability."""

    ensure_runtime_directories()
    stem = batch.source_path.stem
    npy_path = WINDOWS_DIR / f"{stem}_windows.npy"
    csv_path = WINDOWS_DIR / f"{stem}_windows.csv"

    np.save(npy_path, batch.windows)

    flattened_rows: list[dict[str, float | int]] = []
    for window_index, window in enumerate(batch.windows):
        for sample_index, sample in enumerate(window):
            row: dict[str, float | int] = {
                "window_id": window_index,
                "sample_index": sample_index,
                "window_start": batch.start_times[window_index],
                "window_end": batch.end_times[window_index],
                "artifact_fraction": batch.artifact_fraction[window_index],
                "padding_applied": int(batch.padding_applied[window_index]),
            }
            for channel_index, channel_name in enumerate(batch.channel_names):
                row[channel_name] = float(sample[channel_index])
            flattened_rows.append(row)

    pd.DataFrame(flattened_rows).to_csv(csv_path, index=False)
    return {"windows_csv": str(csv_path), "windows_npy": str(npy_path)}
