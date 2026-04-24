from __future__ import annotations

import shutil
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from NeuroSanket import run_batch_analysis, run_realtime_simulation
from NeuroSanket.utils.config import AnalysisConfig


WORKSPACE_TMP = Path("tests") / ".tmp"


def build_synthetic_eeg_frame(duration_seconds: int = 30, sampling_rate: int = 128) -> pd.DataFrame:
    samples = duration_seconds * sampling_rate
    timestamps = np.arange(samples) / sampling_rate
    alpha = np.sin(2 * np.pi * 10 * timestamps)
    beta = 0.5 * np.sin(2 * np.pi * 20 * timestamps)
    theta = 0.8 * np.sin(2 * np.pi * 6 * timestamps)

    frame = pd.DataFrame(
        {
            "timestamp": timestamps,
            "F3": alpha + 0.05 * np.random.RandomState(1).normal(size=samples),
            "F4": alpha + beta + 0.05 * np.random.RandomState(2).normal(size=samples),
            "C3": theta + 0.03 * np.random.RandomState(3).normal(size=samples),
            "C4": theta + beta + 0.03 * np.random.RandomState(4).normal(size=samples),
            "acc_x": 0.01 * np.random.RandomState(5).normal(size=samples),
            "acc_y": 0.01 * np.random.RandomState(6).normal(size=samples),
            "acc_z": 0.01 * np.random.RandomState(7).normal(size=samples),
            "ppg_ir": 0.6 * np.sin(2 * np.pi * 1.2 * timestamps) + 0.02 * np.random.RandomState(8).normal(size=samples),
        }
    )

    start = 15 * sampling_rate
    end = 20 * sampling_rate
    anomaly_wave = 2.5 * np.sin(2 * np.pi * 32 * timestamps[start:end])
    frame.loc[start:end - 1, ["F3", "F4", "C3", "C4"]] += anomaly_wave[:, None]
    frame.loc[start:end - 1, "acc_x"] += 1.8
    return frame


class NeuroSanketCoreTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(WORKSPACE_TMP, ignore_errors=True)

    def test_batch_pipeline_produces_summary_and_artifacts(self) -> None:
        config = AnalysisConfig()
        config.preprocessing.sampling_rate = 128.0
        config.channels.timestamp_column = "timestamp"
        config.channels.eeg_columns = ("F3", "F4", "C3", "C4")
        config.channels.accelerometer_columns = ("acc_x", "acc_y", "acc_z")
        config.channels.ppg_columns = ("ppg_ir",)
        config.channels.left_frontal_channel = "F3"
        config.channels.right_frontal_channel = "F4"

        WORKSPACE_TMP.mkdir(parents=True, exist_ok=True)
        source_path = WORKSPACE_TMP / "synthetic_eeg_batch.csv"
        build_synthetic_eeg_frame().to_csv(source_path, index=False)
        result = run_batch_analysis(source_path, config=config)

        visualization = result["visualization"]
        self.assertGreaterEqual(visualization.summary["total_windows"], 1)
        self.assertIn("raw_eeg", visualization.charts)
        self.assertTrue(result["artifacts"])
        self.assertGreaterEqual(visualization.summary["abnormal_windows"], 1)
        for artifact_path in result["artifacts"].values():
            Path(artifact_path).unlink(missing_ok=True)
        source_path.unlink(missing_ok=True)

    def test_realtime_pipeline_returns_timeline(self) -> None:
        config = AnalysisConfig()
        config.preprocessing.sampling_rate = 128.0
        config.channels.timestamp_column = "timestamp"
        config.channels.eeg_columns = ("F3", "F4", "C3", "C4")
        config.channels.accelerometer_columns = ("acc_x", "acc_y", "acc_z")
        config.channels.ppg_columns = ("ppg_ir",)
        config.channels.left_frontal_channel = "F3"
        config.channels.right_frontal_channel = "F4"
        config.realtime.chunk_seconds = 1.0
        config.realtime.emit_every_seconds = 5.0

        WORKSPACE_TMP.mkdir(parents=True, exist_ok=True)
        source_path = WORKSPACE_TMP / "synthetic_eeg_realtime.csv"
        build_synthetic_eeg_frame().to_csv(source_path, index=False)
        result = run_realtime_simulation(source_path, config=config)

        self.assertTrue(result["timeline"])
        self.assertIn("alerts", result)
        source_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
