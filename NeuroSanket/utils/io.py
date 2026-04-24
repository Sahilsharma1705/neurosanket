"""I/O helpers for EEG sources and persisted pipeline artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .config import AnalysisConfig, ChannelConfig
from .paths import ALERTS_DIR, FEATURES_DIR, PROCESSED_EEG_DIR, ensure_runtime_directories
from .types import EEGRecord, FeatureBundle, PreprocessedEEG


SUPPORTED_FILE_EXTENSIONS = {".csv", ".tsv", ".txt", ".json", ".npy", ".ftr", ".feather"}
TIMESTAMP_CANDIDATES = ("timestamp", "time", "time_sec", "time_s", "datetime", "ts")
ACCEL_KEYWORDS = ("acc", "accel", "motion", "imu", "gyro")
PPG_KEYWORDS = ("ppg", "pulse", "ir", "red", "spo2", "heart", "hr")
NON_SIGNAL_COLUMNS = {
    "id",
    "label",
    "target",
    "y",
    "series_id",
    "p_id",
    "patient_id",
    "window_id",
    "onset",
    "offset",
}


def load_dataframe(path: str | Path) -> pd.DataFrame:
    """Load a structured EEG source into a DataFrame."""

    source_path = Path(path)
    suffix = source_path.suffix.lower()
    if suffix == ".edf":
        raise RuntimeError(
            "EDF input is detected, but this workspace does not yet include an EDF parser. "
            "Convert the file to CSV/NPY/Feather or add an EDF dependency such as 'mne' or 'pyedflib'."
        )
    if suffix not in SUPPORTED_FILE_EXTENSIONS:
        raise ValueError(f"Unsupported EEG source format '{suffix}'.")

    if suffix in {".csv", ".txt"}:
        return pd.read_csv(source_path)
    if suffix == ".tsv":
        return pd.read_csv(source_path, sep="\t")
    if suffix in {".json"}:
        with source_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, dict) and "samples" in payload:
            payload = payload["samples"]
        return pd.DataFrame(payload)
    if suffix == ".npy":
        array = np.load(source_path, allow_pickle=True)
        if array.ndim == 1:
            array = array[:, np.newaxis]
        if array.ndim != 2:
            raise ValueError("Only 1D/2D .npy EEG arrays are supported.")
        return pd.DataFrame(array, columns=[f"ch_{idx + 1}" for idx in range(array.shape[1])])
    if suffix in {".ftr", ".feather"}:
        try:
            return pd.read_feather(source_path)
        except ImportError as exc:
            raise RuntimeError(
                "Feather input requires the optional 'pyarrow' dependency. "
                "Install it or convert the file to CSV/NPY before analysis."
            ) from exc
    raise ValueError(f"Unsupported EEG source format '{suffix}'.")


def _parse_timestamp_series(series: pd.Series) -> np.ndarray | None:
    """Convert timestamps to seconds from recording start when possible."""

    if series.empty:
        return None
    if pd.api.types.is_numeric_dtype(series):
        numeric = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
        return numeric - numeric[np.isfinite(numeric)][0]
    parsed = pd.to_datetime(series, errors="coerce", utc=True)
    if parsed.notna().sum() < max(3, int(len(parsed) * 0.6)):
        return None
    first_valid = parsed.dropna().iloc[0]
    seconds = (parsed - first_valid).dt.total_seconds().to_numpy(dtype=float)
    return seconds


def estimate_sampling_rate(timestamps: np.ndarray | None) -> float | None:
    """Estimate sampling frequency from timestamp spacing."""

    if timestamps is None or len(timestamps) < 3:
        return None
    diffs = np.diff(timestamps)
    finite_diffs = diffs[np.isfinite(diffs) & (diffs > 0)]
    if finite_diffs.size == 0:
        return None
    median_dt = float(np.median(finite_diffs))
    if median_dt <= 0:
        return None
    return round(1.0 / median_dt, 4)


def _coerce_numeric_columns(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    coerced = frame.copy()
    for column in columns:
        coerced[column] = pd.to_numeric(coerced[column], errors="coerce")
    return coerced


def infer_channel_groups(frame: pd.DataFrame, config: ChannelConfig) -> dict[str, Any]:
    """Infer EEG, accelerometer, PPG, and timestamp columns from a table."""

    timestamp_column = config.timestamp_column
    if timestamp_column is None:
        for candidate in TIMESTAMP_CANDIDATES:
            matches = [column for column in frame.columns if column.lower() == candidate]
            if matches:
                timestamp_column = matches[0]
                break

    numeric_candidates: list[str] = []
    for column in frame.columns:
        if column == timestamp_column or column.lower() in NON_SIGNAL_COLUMNS:
            continue
        sample = pd.to_numeric(frame[column], errors="coerce")
        if sample.notna().sum() >= max(3, int(len(sample) * 0.4)):
            numeric_candidates.append(column)

    accelerometer_columns = list(config.accelerometer_columns)
    if not accelerometer_columns:
        accelerometer_columns = [
            column
            for column in numeric_candidates
            if any(keyword in column.lower() for keyword in ACCEL_KEYWORDS)
        ]

    ppg_columns = list(config.ppg_columns)
    if not ppg_columns:
        ppg_columns = [
            column
            for column in numeric_candidates
            if any(keyword in column.lower() for keyword in PPG_KEYWORDS) and column not in accelerometer_columns
        ]

    eeg_columns = list(config.eeg_columns)
    if not eeg_columns:
        eeg_columns = [
            column
            for column in numeric_candidates
            if column not in accelerometer_columns and column not in ppg_columns
        ]

    if len(eeg_columns) < 2:
        raise ValueError(
            "Unable to infer EEG channels. Provide 'eeg_columns' explicitly or use a file with at least two numeric EEG channels."
        )

    return {
        "timestamp_column": timestamp_column,
        "eeg_columns": eeg_columns,
        "accelerometer_columns": accelerometer_columns,
        "ppg_columns": ppg_columns,
    }


def load_eeg_record(path: str | Path, config: AnalysisConfig) -> EEGRecord:
    """Load and normalize an EEG recording from disk."""

    source_path = Path(path).resolve()
    frame = load_dataframe(source_path)
    groups = infer_channel_groups(frame, config.channels)
    columns_to_coerce = groups["eeg_columns"] + groups["accelerometer_columns"] + groups["ppg_columns"]
    frame = _coerce_numeric_columns(frame, columns_to_coerce)

    timestamp_column = groups["timestamp_column"]
    timestamps = _parse_timestamp_series(frame[timestamp_column]) if timestamp_column else None
    if timestamps is None:
        sampling_rate = config.preprocessing.sampling_rate or 256.0
        timestamps = np.arange(len(frame), dtype=float) / sampling_rate
    else:
        sampling_rate = config.preprocessing.sampling_rate or estimate_sampling_rate(timestamps) or 256.0

    if timestamp_column:
        order = np.argsort(np.nan_to_num(timestamps, nan=np.inf))
        frame = frame.iloc[order].reset_index(drop=True)
        timestamps = timestamps[order]

    eeg = frame[groups["eeg_columns"]].to_numpy(dtype=float)
    accelerometer = None
    if groups["accelerometer_columns"]:
        accelerometer = frame[groups["accelerometer_columns"]].to_numpy(dtype=float)
    ppg = None
    if groups["ppg_columns"]:
        ppg = frame[groups["ppg_columns"]].to_numpy(dtype=float)

    return EEGRecord(
        source_path=source_path,
        sampling_rate=float(sampling_rate),
        timestamps=timestamps.astype(float),
        eeg=eeg,
        channel_names=list(groups["eeg_columns"]),
        accelerometer=accelerometer,
        accelerometer_names=list(groups["accelerometer_columns"]),
        ppg=ppg,
        ppg_names=list(groups["ppg_columns"]),
        metadata={
            "timestamp_column": timestamp_column,
            "rows": int(len(frame)),
            "columns": list(frame.columns),
        },
    )


def persist_preprocessed_signal(signal: PreprocessedEEG) -> dict[str, str]:
    """Save processed EEG arrays for inspection and downstream reuse."""

    ensure_runtime_directories()
    stem = signal.source_path.stem
    csv_path = PROCESSED_EEG_DIR / f"{stem}_processed.csv"
    npy_path = PROCESSED_EEG_DIR / f"{stem}_processed.npy"

    data: dict[str, Any] = {"timestamp": signal.timestamps, "artifact_mask": signal.artifact_mask.astype(int)}
    for index, name in enumerate(signal.channel_names):
        data[f"raw_{name}"] = signal.raw_eeg[:, index]
        data[f"clean_{name}"] = signal.clean_eeg[:, index]
    for reason, mask in signal.artifact_reasons.items():
        data[f"artifact_{reason}"] = mask.astype(int)

    pd.DataFrame(data).to_csv(csv_path, index=False)
    np.save(npy_path, signal.clean_eeg)
    return {"processed_csv": str(csv_path), "processed_npy": str(npy_path)}


def persist_feature_bundle(source_path: Path, bundle: FeatureBundle) -> str:
    """Save engineered features for auditing."""

    ensure_runtime_directories()
    feature_path = FEATURES_DIR / f"{source_path.stem}_features.csv"
    bundle.frame.to_csv(feature_path, index=False)
    return str(feature_path)


def persist_alerts(source_path: Path, alerts: list[dict[str, Any]]) -> str:
    """Save alert objects for downstream systems."""

    ensure_runtime_directories()
    alert_path = ALERTS_DIR / f"{source_path.stem}_alerts.json"
    with alert_path.open("w", encoding="utf-8") as handle:
        json.dump(alerts, handle, indent=2)
    return str(alert_path)


def list_candidate_sources(base_paths: list[Path]) -> list[dict[str, Any]]:
    """List likely EEG sources under the given roots."""

    candidates: list[dict[str, Any]] = []
    for base_path in base_paths:
        if not base_path.exists():
            continue
        for path in sorted(base_path.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_FILE_EXTENSIONS.union({".edf"}):
                continue
            candidates.append(
                {
                    "name": path.name,
                    "path": str(path),
                    "extension": path.suffix.lower(),
                    "size_bytes": path.stat().st_size,
                    "warning": (
                        "Requires EDF conversion or an EDF parser dependency"
                        if path.suffix.lower() == ".edf"
                        else "Feather sources need pyarrow installed"
                        if path.suffix.lower() in {".ftr", ".feather"}
                        else None
                    ),
                }
            )
    return candidates
