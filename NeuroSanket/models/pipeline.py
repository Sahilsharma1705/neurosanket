"""Two-stage inference orchestration for NeuroSanket."""

from __future__ import annotations

import numpy as np

from NeuroSanket.utils.config import AnalysisConfig
from NeuroSanket.utils.types import FeatureBundle, InferenceResult, WindowBatch

from .autoencoder import BaselineConv1DAutoencoder
from .eegnet import FeatureAwareEEGNetFallback


class NeuroSanketModelPipeline:
    """Combines the stage-1 autoencoder and stage-2 classifier."""

    def __init__(self, config: AnalysisConfig) -> None:
        self.config = config
        self.autoencoder = BaselineConv1DAutoencoder()
        self.classifier = FeatureAwareEEGNetFallback()

    def fit(self, windows: WindowBatch, features: FeatureBundle) -> None:
        clean_mask = windows.artifact_fraction <= 0.30
        self.autoencoder.fit(windows.windows, clean_mask=clean_mask)
        self.classifier.fit(features.frame)

    def infer(self, windows: WindowBatch, features: FeatureBundle) -> InferenceResult:
        reconstruction_error = self.autoencoder.score(windows.windows)
        abnormal_probability = self.classifier.predict_proba(
            features.frame,
            reconstruction_error=reconstruction_error,
            artifact_fraction=windows.artifact_fraction,
        )

        reference_error = self.autoencoder.baseline_error or float(np.median(reconstruction_error)) or 1e-6
        normalized_reconstruction = np.clip(reconstruction_error / (reference_error * 2.0 + 1e-6), 0.0, 1.5)
        anomaly_score = np.clip(
            (0.55 * normalized_reconstruction) + (0.35 * abnormal_probability) + (0.10 * windows.artifact_fraction),
            0.0,
            1.0,
        )
        threshold = self.config.models.anomaly_threshold
        classification = ["abnormal" if score >= threshold else "normal" for score in anomaly_score]
        confidence = np.maximum(abnormal_probability, 1.0 - abnormal_probability)

        return InferenceResult(
            reconstruction_error=reconstruction_error.astype(float),
            abnormal_probability=abnormal_probability.astype(float),
            anomaly_score=anomaly_score.astype(float),
            classification=classification,
            confidence=confidence.astype(float),
            baseline_reconstruction_error=float(reference_error),
            feature_reference={key: float(value) for key, value in self.classifier.feature_reference.items()},
        )
