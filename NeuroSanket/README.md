# NeuroSanket

NeuroSanket is an additive EEG anomaly-detection pipeline layered onto the existing portal in this repository. It keeps the original patient-management flows intact while adding a modular signal-processing and alerting stack.

## Package layout

- `NeuroSanket/data/`: persisted processed signals, windows, features, and alerts
- `NeuroSanket/preprocessing/`: timestamp alignment, bandpass/notch filtering, normalization, artifact masks, windowing
- `NeuroSanket/feature_engineering/`: band powers, Hjorth parameters, FAA
- `NeuroSanket/models/`: stage-1 autoencoder builder and stage-2 classifier builder with runnable fallbacks
- `NeuroSanket/realtime/`: rolling-window simulation pipeline
- `NeuroSanket/alerts/`: JSON alert generation
- `NeuroSanket/visualization/`: dashboard-ready chart serialization
- `NeuroSanket/api/`: FastAPI router for analysis and real-time simulation

## FastAPI endpoints

- `GET /api/neurosanket/health`
- `GET /api/neurosanket/sources`
- `POST /api/neurosanket/analyze`
- `POST /api/neurosanket/realtime`
- `GET /neurosanket`

## Notes

- `.ftr` / Feather sources need `pyarrow`; install `requirements-ml.txt` if you want to analyze those files directly.
- The pipeline is runnable without TensorFlow through lightweight fallback scorers.
- If TensorFlow is installed, the package also exposes builders for the requested Conv1D autoencoder and EEGNet-style classifier.
