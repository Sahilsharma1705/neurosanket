"""Stage 2 lightweight classifier with an optional TensorFlow EEGNet-like build."""

from __future__ import annotations

import numpy as np
import pandas as pd


class FeatureAwareEEGNetFallback:
    """A deterministic classifier that mimics a lightweight abnormality stage."""

    def __init__(self) -> None:
        self.feature_reference: dict[str, float] = {}
        self.feature_scale: dict[str, float] = {}

    def fit(self, feature_frame: pd.DataFrame) -> None:
        numeric_frame = feature_frame.select_dtypes(include=["number"])
        self.feature_reference = numeric_frame.median().to_dict()
        mad = (numeric_frame - numeric_frame.median()).abs().median()
        safe_mad = mad.replace(0.0, 1.0)
        self.feature_scale = safe_mad.to_dict()

    def predict_proba(
        self,
        feature_frame: pd.DataFrame,
        reconstruction_error: np.ndarray,
        artifact_fraction: np.ndarray,
    ) -> np.ndarray:
        if not self.feature_reference:
            raise RuntimeError("Classifier fallback must be fit before inference.")

        numeric_frame = feature_frame.select_dtypes(include=["number"]).copy()
        deviations = []
        for column in numeric_frame.columns:
            reference = self.feature_reference.get(column, 0.0)
            scale = self.feature_scale.get(column, 1.0) or 1.0
            deviations.append(np.abs((numeric_frame[column] - reference) / scale))
        deviation_score = np.mean(np.vstack(deviations), axis=0)

        recon_reference = float(np.median(reconstruction_error)) or 1e-6
        recon_component = reconstruction_error / (recon_reference * 2.0 + 1e-6)
        quality_penalty = np.clip(artifact_fraction, 0.0, 1.0)
        logits = (0.8 * deviation_score) + (0.9 * recon_component) + (0.4 * quality_penalty) - 1.25
        return 1.0 / (1.0 + np.exp(-logits))


def build_tensorflow_eegnet_classifier(input_shape: tuple[int, int], num_classes: int = 2):
    """Create a compact EEGNet-inspired Conv1D classifier."""

    try:
        from tensorflow.keras import Model
        from tensorflow.keras.layers import (
            Activation,
            BatchNormalization,
            Conv1D,
            Dense,
            Dropout,
            GlobalAveragePooling1D,
            Input,
            SeparableConv1D,
        )
    except ImportError as exc:
        raise RuntimeError(
            "TensorFlow is not installed. Install 'tensorflow-cpu' to build the EEGNet classifier."
        ) from exc

    inputs = Input(shape=input_shape, name="eeg_window")
    x = Conv1D(16, kernel_size=9, padding="same", use_bias=False)(inputs)
    x = BatchNormalization()(x)
    x = Activation("elu")(x)
    x = SeparableConv1D(32, kernel_size=5, padding="same", use_bias=False)(x)
    x = BatchNormalization()(x)
    x = Activation("elu")(x)
    x = Dropout(0.25)(x)
    x = SeparableConv1D(32, kernel_size=3, padding="same", use_bias=False)(x)
    x = BatchNormalization()(x)
    x = Activation("elu")(x)
    x = GlobalAveragePooling1D()(x)
    outputs = Dense(num_classes, activation="softmax", name="classification")(x)
    return Model(inputs=inputs, outputs=outputs, name="neurosanket_eegnet")
