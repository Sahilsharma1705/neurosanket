"""Pydantic schemas for NeuroSanket API endpoints."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AnalysisRequest(BaseModel):
    source_path: str = Field(..., description="Absolute or workspace-relative EEG source path.")
    sampling_rate: float | None = Field(default=None, gt=0)
    timestamp_column: str | None = None
    eeg_columns: list[str] = Field(default_factory=list)
    accelerometer_columns: list[str] = Field(default_factory=list)
    ppg_columns: list[str] = Field(default_factory=list)
    left_frontal_channel: str | None = None
    right_frontal_channel: str | None = None
    persist_outputs: bool = True


class RealtimeRequest(AnalysisRequest):
    chunk_seconds: float = Field(default=1.0, gt=0)
    emit_every_seconds: float = Field(default=5.0, gt=0)


class AnalysisResponse(BaseModel):
    summary: dict[str, Any]
    charts: dict[str, Any]
    alerts: list[dict[str, Any]]
    features: list[dict[str, Any]]
    artifacts: dict[str, str]


class HealthResponse(BaseModel):
    status: str
    service: str
