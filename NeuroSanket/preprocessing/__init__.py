"""EEG preprocessing and window generation."""

from .eeg_pipeline import preprocess_record
from .windowing import create_windows, persist_windows

__all__ = ["create_windows", "persist_windows", "preprocess_record"]
