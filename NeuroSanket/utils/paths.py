"""Filesystem paths for NeuroSanket runtime artifacts."""

from __future__ import annotations

from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = PACKAGE_ROOT / "data"
RAW_EEG_DIR = DATA_ROOT / "raw_eeg"
PROCESSED_EEG_DIR = DATA_ROOT / "processed_eeg"
WINDOWS_DIR = DATA_ROOT / "windows"
FEATURES_DIR = DATA_ROOT / "features"
ALERTS_DIR = DATA_ROOT / "alerts"


def ensure_runtime_directories() -> None:
    """Create runtime directories if they are missing."""

    for path in (DATA_ROOT, RAW_EEG_DIR, PROCESSED_EEG_DIR, WINDOWS_DIR, FEATURES_DIR, ALERTS_DIR):
        path.mkdir(parents=True, exist_ok=True)
