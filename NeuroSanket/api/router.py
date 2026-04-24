"""FastAPI routes for the NeuroSanket EEG pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

from NeuroSanket.pipeline import run_batch_analysis, run_realtime_simulation
from NeuroSanket.utils.config import AnalysisConfig, ChannelConfig
from NeuroSanket.utils.io import list_candidate_sources

from .schemas import AnalysisRequest, AnalysisResponse, HealthResponse, RealtimeRequest


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
EEG_DATA_DIR = WORKSPACE_ROOT / "EEG_DATA"
PATIENT_DATA_DIR = WORKSPACE_ROOT / "patient_data"

router = APIRouter(tags=["NeuroSanket"])


def _resolve_source_path(source_path: str) -> Path:
    candidate = Path(source_path)
    if candidate.is_absolute():
        resolved = candidate.resolve()
    else:
        resolved = (WORKSPACE_ROOT / candidate).resolve()
    try:
        resolved.relative_to(WORKSPACE_ROOT)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Source path must stay inside the workspace.") from exc
    if not resolved.exists():
        raise HTTPException(status_code=404, detail="EEG source file not found.")
    return resolved


def _analysis_config_from_request(request: AnalysisRequest | RealtimeRequest) -> AnalysisConfig:
    config = AnalysisConfig()
    config.persist_outputs = request.persist_outputs
    config.channels = ChannelConfig(
        timestamp_column=request.timestamp_column,
        eeg_columns=tuple(request.eeg_columns),
        accelerometer_columns=tuple(request.accelerometer_columns),
        ppg_columns=tuple(request.ppg_columns),
        left_frontal_channel=request.left_frontal_channel,
        right_frontal_channel=request.right_frontal_channel,
    )
    if request.sampling_rate is not None:
        config.preprocessing.sampling_rate = request.sampling_rate
    if isinstance(request, RealtimeRequest):
        config.realtime.chunk_seconds = request.chunk_seconds
        config.realtime.emit_every_seconds = request.emit_every_seconds
    return config


@router.get("/api/neurosanket/health", response_model=HealthResponse)
def neurosanket_health() -> HealthResponse:
    return HealthResponse(status="ok", service="NeuroSanket")


@router.get("/api/neurosanket/sources")
def list_sources() -> dict[str, Any]:
    return {"files": list_candidate_sources([EEG_DATA_DIR, PATIENT_DATA_DIR])}


@router.post("/api/neurosanket/analyze", response_model=AnalysisResponse)
def analyze_eeg(request: AnalysisRequest) -> AnalysisResponse:
    try:
        source_path = _resolve_source_path(request.source_path)
        analysis = run_batch_analysis(source_path, config=_analysis_config_from_request(request))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    visualization = analysis["visualization"]
    return AnalysisResponse(
        summary=visualization.summary,
        charts=visualization.charts,
        alerts=visualization.alerts,
        features=visualization.features,
        artifacts=visualization.artifacts,
    )


@router.post("/api/neurosanket/realtime")
def analyze_realtime(request: RealtimeRequest) -> dict[str, Any]:
    try:
        source_path = _resolve_source_path(request.source_path)
        simulation = run_realtime_simulation(source_path, config=_analysis_config_from_request(request))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return simulation
