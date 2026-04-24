"""CLI wrapper for the NeuroSanket real-time EEG simulation pipeline."""

from __future__ import annotations

import argparse
import json

from NeuroSanket import run_realtime_simulation


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the NeuroSanket real-time EEG simulation pipeline.")
    parser.add_argument("source_path", help="Path to a CSV/JSON/NPY/feather EEG source file.")
    parser.add_argument("--sampling-rate", type=float, default=None, help="Override sampling rate in Hz.")
    parser.add_argument("--chunk-seconds", type=float, default=1.0, help="Streaming chunk duration in seconds.")
    parser.add_argument("--emit-every-seconds", type=float, default=5.0, help="Window emission cadence in seconds.")
    args = parser.parse_args()

    from NeuroSanket.utils.config import AnalysisConfig

    config = AnalysisConfig()
    config.preprocessing.sampling_rate = args.sampling_rate
    config.realtime.chunk_seconds = args.chunk_seconds
    config.realtime.emit_every_seconds = args.emit_every_seconds

    result = run_realtime_simulation(args.source_path, config=config)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
