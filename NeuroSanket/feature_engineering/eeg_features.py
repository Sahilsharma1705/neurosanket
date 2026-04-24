"""Band power, Hjorth, and FAA feature extraction."""

from __future__ import annotations

import numpy as np
import pandas as pd

from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.types import FeatureBundle, WindowBatch


BANDS = {
    "delta": (0.5, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 12.0),
    "beta": (12.0, 30.0),
    "gamma": (30.0, 45.0),
}


def _power_spectral_density(window: np.ndarray, sampling_rate: float) -> tuple[np.ndarray, np.ndarray]:
    """Compute a simple FFT-based PSD for a single window."""

    centered = window - np.mean(window, axis=0, keepdims=True)
    fft = np.fft.rfft(centered, axis=0)
    power = (np.abs(fft) ** 2) / max(window.shape[0], 1)
    frequencies = np.fft.rfftfreq(window.shape[0], d=1.0 / sampling_rate)
    return frequencies, power


def _band_powers(window: np.ndarray, sampling_rate: float) -> dict[str, np.ndarray]:
    """Integrate PSD values over standard EEG bands."""

    frequencies, power = _power_spectral_density(window, sampling_rate)
    output: dict[str, np.ndarray] = {}
    for band, (low, high) in BANDS.items():
        mask = (frequencies >= low) & (frequencies <= high)
        if not np.any(mask):
            output[band] = np.zeros(window.shape[1], dtype=float)
            continue
        output[band] = np.trapezoid(power[mask, :], frequencies[mask], axis=0)
    return output


def _hjorth_parameters(window: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Calculate Hjorth activity, mobility, and complexity per channel."""

    first_derivative = np.diff(window, axis=0, prepend=window[:1, :])
    second_derivative = np.diff(first_derivative, axis=0, prepend=first_derivative[:1, :])

    activity = np.var(window, axis=0)
    derivative_variance = np.var(first_derivative, axis=0)
    second_variance = np.var(second_derivative, axis=0)

    safe_activity = np.where(activity < 1e-8, 1.0, activity)
    safe_derivative = np.where(derivative_variance < 1e-8, 1.0, derivative_variance)

    mobility = np.sqrt(derivative_variance / safe_activity)
    complexity = np.sqrt(second_variance / safe_derivative) / np.where(mobility < 1e-8, 1.0, mobility)
    return activity, mobility, complexity


def _resolve_frontal_channels(batch: WindowBatch, config: AnalysisConfig) -> tuple[int, int]:
    """Select left/right frontal channels for FAA."""

    names = [name.lower() for name in batch.channel_names]
    left_name = config.channels.left_frontal_channel.lower() if config.channels.left_frontal_channel else None
    right_name = config.channels.right_frontal_channel.lower() if config.channels.right_frontal_channel else None

    if left_name and left_name in names and right_name and right_name in names:
        return names.index(left_name), names.index(right_name)

    preferred_pairs = [("fp1", "fp2"), ("f3", "f4"), ("af3", "af4")]
    for left_candidate, right_candidate in preferred_pairs:
        if left_candidate in names and right_candidate in names:
            return names.index(left_candidate), names.index(right_candidate)

    return 0, min(1, len(batch.channel_names) - 1)


def extract_feature_bundle(batch: WindowBatch, config: AnalysisConfig) -> FeatureBundle:
    """Create a feature table for every EEG window."""

    left_index, right_index = _resolve_frontal_channels(batch, config)
    records: list[dict[str, float | int | str]] = []

    for window_index, window in enumerate(batch.windows):
        band_powers = _band_powers(window, batch.sampling_rate)
        activity, mobility, complexity = _hjorth_parameters(window)
        alpha_left = float(band_powers["alpha"][left_index])
        alpha_right = float(band_powers["alpha"][right_index])
        faa = float(np.log(alpha_right + 1e-8) - np.log(alpha_left + 1e-8))

        record: dict[str, float | int | str] = {
            "window_id": window_index,
            "window_start": float(batch.start_times[window_index]),
            "window_end": float(batch.end_times[window_index]),
            "artifact_fraction": float(batch.artifact_fraction[window_index]),
            "signal_quality": float(1.0 - batch.artifact_fraction[window_index]),
            "faa": faa,
            "hjorth_activity_mean": float(np.mean(activity)),
            "hjorth_mobility_mean": float(np.mean(mobility)),
            "hjorth_complexity_mean": float(np.mean(complexity)),
            "frontal_alpha_left": alpha_left,
            "frontal_alpha_right": alpha_right,
        }

        for band_name, values in band_powers.items():
            record[f"band_{band_name}_mean"] = float(np.mean(values))
            record[f"band_{band_name}_max"] = float(np.max(values))

        records.append(record)

    frame = pd.DataFrame(records)
    numeric_frame = frame.select_dtypes(include=["number"])
    baseline_source = frame.loc[frame["artifact_fraction"] <= 0.30]
    if baseline_source.empty:
        baseline_source = frame
    baseline = baseline_source.select_dtypes(include=["number"]).median().to_dict()
    return FeatureBundle(frame=frame, baseline={key: float(value) for key, value in baseline.items()})
