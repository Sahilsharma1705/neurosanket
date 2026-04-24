"""Stage 1 anomaly model: Conv1D autoencoder with a runnable fallback."""

from __future__ import annotations

import numpy as np


class BaselineConv1DAutoencoder:
    """A lightweight surrogate autoencoder used when trained weights are unavailable."""

    def __init__(self) -> None:
        self.template: np.ndarray | None = None
        self.baseline_error: float = 0.0

    def fit(self, windows: np.ndarray, clean_mask: np.ndarray | None = None) -> None:
        if windows.size == 0:
            raise ValueError("Cannot fit autoencoder surrogate on empty windows.")
        selected = windows
        if clean_mask is not None and np.any(clean_mask):
            selected = windows[clean_mask]
        self.template = np.median(selected, axis=0)
        baseline_scores = self.score(selected)
        self.baseline_error = float(np.median(baseline_scores))

    def reconstruct(self, windows: np.ndarray) -> np.ndarray:
        if self.template is None:
            raise RuntimeError("Autoencoder surrogate must be fit before inference.")
        return np.repeat(self.template[np.newaxis, :, :], windows.shape[0], axis=0)

    def score(self, windows: np.ndarray) -> np.ndarray:
        reconstructions = self.reconstruct(windows)
        return np.mean((windows - reconstructions) ** 2, axis=(1, 2))


def build_tensorflow_autoencoder(input_shape: tuple[int, int]):
    """Create the requested Conv1D encoder-decoder using UpSampling layers."""

    try:
        from tensorflow.keras import Model
        from tensorflow.keras.layers import Conv1D, Input, MaxPooling1D, UpSampling1D
    except ImportError as exc:
        raise RuntimeError(
            "TensorFlow is not installed. Install 'tensorflow-cpu' to build the Conv1D autoencoder."
        ) from exc

    inputs = Input(shape=input_shape, name="eeg_window")
    encoded = Conv1D(32, kernel_size=7, activation="relu", padding="same")(inputs)
    encoded = MaxPooling1D(pool_size=2, padding="same")(encoded)
    encoded = Conv1D(16, kernel_size=5, activation="relu", padding="same")(encoded)
    encoded = MaxPooling1D(pool_size=2, padding="same")(encoded)

    decoded = Conv1D(16, kernel_size=5, activation="relu", padding="same")(encoded)
    decoded = UpSampling1D(size=2)(decoded)
    decoded = Conv1D(32, kernel_size=7, activation="relu", padding="same")(decoded)
    decoded = UpSampling1D(size=2)(decoded)
    outputs = Conv1D(input_shape[1], kernel_size=3, activation="linear", padding="same")(decoded)
    return Model(inputs=inputs, outputs=outputs, name="neurosanket_conv1d_autoencoder")
