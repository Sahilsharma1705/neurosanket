"""Signal conditioning and artifact marking for EEG streams."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.types import EEGRecord, PreprocessedEEG


def _interpolate_nan_columns(data: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fill missing samples channel-wise while preserving a missing-row mask."""

    repaired = np.asarray(data, dtype=float).copy()
    missing_mask = np.any(~np.isfinite(repaired), axis=1)
    rows = np.arange(repaired.shape[0], dtype=float)
    for index in range(repaired.shape[1]):
        column = repaired[:, index]
        valid = np.isfinite(column)
        if not np.any(valid):
            repaired[:, index] = 0.0
            continue
        repaired[:, index] = np.interp(rows, rows[valid], column[valid])
    return repaired, missing_mask


def _resample_uniform(timestamps: np.ndarray, data: np.ndarray, sampling_rate: float) -> tuple[np.ndarray, np.ndarray]:
    """Resample signals to a uniform timeline."""

    clean_time = np.asarray(timestamps, dtype=float)
    unique_mask = np.concatenate(([True], np.diff(clean_time) > 0))
    clean_time = clean_time[unique_mask]
    clean_data = data[unique_mask]
    if clean_time.size < 2:
        uniform_time = np.arange(len(clean_data), dtype=float) / sampling_rate
        return uniform_time, clean_data

    duration = clean_time[-1] - clean_time[0]
    if duration <= 0:
        uniform_time = np.arange(len(clean_data), dtype=float) / sampling_rate
        return uniform_time, clean_data

    step = 1.0 / sampling_rate
    uniform_time = np.arange(clean_time[0], clean_time[-1] + (step * 0.5), step)
    resampled = np.empty((uniform_time.size, clean_data.shape[1]), dtype=float)
    for index in range(clean_data.shape[1]):
        resampled[:, index] = np.interp(uniform_time, clean_time, clean_data[:, index])
    return uniform_time - uniform_time[0], resampled


def _fft_filter(data: np.ndarray, sampling_rate: float, lowcut: float, highcut: float, notch: float, notch_width: float) -> np.ndarray:
    """Apply a lightweight bandpass and notch filter in the frequency domain."""

    filtered = np.empty_like(data, dtype=float)
    frequencies = np.fft.rfftfreq(data.shape[0], d=1.0 / sampling_rate)
    band_mask = (frequencies >= lowcut) & (frequencies <= highcut)
    notch_mask = np.abs(frequencies - notch) <= max(notch_width, 0.5)

    for channel_index in range(data.shape[1]):
        channel = data[:, channel_index] - np.nanmean(data[:, channel_index])
        spectrum = np.fft.rfft(channel)
        spectrum[~band_mask] = 0.0
        if notch > 0:
            spectrum[notch_mask] = 0.0
        filtered[:, channel_index] = np.fft.irfft(spectrum, n=data.shape[0])
    return filtered


def _zscore_normalize_and_clip(data: np.ndarray, threshold: float) -> np.ndarray:
    """Normalize channel-wise and clip extreme outliers."""

    mean = np.mean(data, axis=0, keepdims=True)
    std = np.std(data, axis=0, keepdims=True)
    std = np.where(std < 1e-6, 1.0, std)
    normalized = (data - mean) / std
    return np.clip(normalized, -threshold, threshold)


def _moving_std_mask(data: np.ndarray, window_size: int, threshold: float) -> np.ndarray:
    """Mark near-flatline segments."""

    if window_size <= 1:
        return np.zeros(data.shape[0], dtype=bool)
    flatline = np.zeros(data.shape[0], dtype=bool)
    for start in range(0, data.shape[0], max(1, window_size // 2)):
        end = min(data.shape[0], start + window_size)
        segment = data[start:end]
        if np.nanmean(np.std(segment, axis=0)) < threshold:
            flatline[start:end] = True
    return flatline


def _artifact_mask_from_auxiliary(data: np.ndarray | None, z_threshold: float) -> np.ndarray | None:
    """Create an artifact mask from accelerometer or PPG side channels."""

    if data is None or data.size == 0:
        return None
    repaired, _ = _interpolate_nan_columns(data)
    if repaired.shape[1] == 1:
        signal = repaired[:, 0]
    else:
        signal = np.linalg.norm(repaired, axis=1)
    derivative = np.diff(signal, prepend=signal[0])
    mean = float(np.mean(derivative))
    std = float(np.std(derivative)) or 1.0
    z_score = np.abs((derivative - mean) / std)
    return z_score >= z_threshold


def preprocess_record(record: EEGRecord, config: AnalysisConfig) -> PreprocessedEEG:
    """Apply timestamp alignment, filtering, normalization, and artifact marking."""

    preprocessing = config.preprocessing
    repaired_eeg, missing_rows = _interpolate_nan_columns(record.eeg)
    timestamps, aligned_eeg = _resample_uniform(record.timestamps, repaired_eeg, record.sampling_rate)

    accelerometer = None
    if record.accelerometer is not None:
        repaired_acc, _ = _interpolate_nan_columns(record.accelerometer)
        _, accelerometer = _resample_uniform(record.timestamps, repaired_acc, record.sampling_rate)

    ppg = None
    if record.ppg is not None:
        repaired_ppg, _ = _interpolate_nan_columns(record.ppg)
        _, ppg = _resample_uniform(record.timestamps, repaired_ppg, record.sampling_rate)

    filtered_eeg = _fft_filter(
        aligned_eeg,
        sampling_rate=record.sampling_rate,
        lowcut=preprocessing.lowcut_hz,
        highcut=preprocessing.highcut_hz,
        notch=preprocessing.notch_hz,
        notch_width=preprocessing.notch_bandwidth_hz,
    )
    clean_eeg = _zscore_normalize_and_clip(filtered_eeg, preprocessing.zscore_clip_threshold)

    artifact_window = max(2, int(record.sampling_rate * preprocessing.artifact_window_seconds))
    amplitude_z = np.abs(clean_eeg) >= preprocessing.zscore_clip_threshold
    amplitude_mask = np.any(amplitude_z, axis=1)
    flatline_mask = _moving_std_mask(clean_eeg, artifact_window, preprocessing.flatline_std_threshold)
    motion_mask = _artifact_mask_from_auxiliary(accelerometer, preprocessing.accelerometer_motion_z)
    ppg_mask = _artifact_mask_from_auxiliary(ppg, preprocessing.ppg_noise_z)

    expanded_missing = np.interp(
        timestamps,
        np.linspace(timestamps[0], timestamps[-1], num=len(missing_rows), endpoint=True),
        missing_rows.astype(float),
        left=missing_rows[0],
        right=missing_rows[-1],
    ) >= 0.5

    artifact_reasons: dict[str, np.ndarray] = {
        "missing_or_corrupted": expanded_missing.astype(bool),
        "amplitude_spike": amplitude_mask.astype(bool),
        "flatline": flatline_mask.astype(bool),
    }
    if motion_mask is not None:
        artifact_reasons["motion"] = motion_mask.astype(bool)
    if ppg_mask is not None:
        artifact_reasons["ppg_noise"] = ppg_mask.astype(bool)

    artifact_mask = np.zeros(clean_eeg.shape[0], dtype=bool)
    for mask in artifact_reasons.values():
        artifact_mask |= mask

    signal_quality = float(1.0 - np.mean(artifact_mask)) if artifact_mask.size else 1.0

    return PreprocessedEEG(
        source_path=record.source_path,
        sampling_rate=record.sampling_rate,
        timestamps=timestamps,
        raw_eeg=aligned_eeg,
        clean_eeg=clean_eeg,
        artifact_mask=artifact_mask,
        artifact_reasons=artifact_reasons,
        channel_names=record.channel_names,
        metadata={
            **record.metadata,
            "signal_quality": round(signal_quality, 4),
            "sampling_rate": record.sampling_rate,
            "accelerometer_channels": record.accelerometer_names,
            "ppg_channels": record.ppg_names,
        },
    )
