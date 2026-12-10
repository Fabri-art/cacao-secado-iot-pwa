from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SensorReadingIn(BaseModel):
    """Input payload for a single local IoT node observation."""

    model_config = ConfigDict(extra="forbid")

    reading_uuid: UUID
    node_id: str = Field(..., min_length=1, max_length=50)
    lot_code: str | None = Field(default=None, max_length=50)
    temperature_c: float | None = Field(default=None, ge=-50.0, le=100.0)
    humidity_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    rain_mm: float = Field(default=0.0, ge=0.0)
    rain_tips: int = Field(default=0, ge=0)
    sensor_status: str = Field(default="OK", min_length=1, max_length=20)
    captured_at: datetime
    sync_mode: str = Field(default="ONLINE", min_length=1, max_length=20)

    @field_validator("captured_at")
    @classmethod
    def ensure_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class ReadingsBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    readings: list[SensorReadingIn] = Field(default_factory=list)


class ReadingsBatchResponse(BaseModel):
    inserted: int = Field(..., ge=0)
    duplicates_ignored: int = Field(..., ge=0)


class ObservationOut(BaseModel):
    """Strictly local IoT observation payload (never mixed with external forecast fields)."""

    id: int
    source_label: Literal["Nodo IoT Local"] = "Nodo IoT Local"
    reading_uuid: UUID
    node_id: str
    lot_code: str | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    rain_mm: float
    rain_tips: int
    sensor_status: str
    captured_at: datetime
    received_at: datetime
    sync_mode: str
    age_minutes: float | None = None
    is_stale: bool | None = None


class ForecastOut(BaseModel):
    """Strictly external weather forecast payload (never mixed with local IoT fields)."""

    id: int
    source_name: str
    location_name: str
    precip_prob_pct: int | None = None
    precip_expected_mm: float | None = None
    forecast_category: str | None = None
    issued_at: datetime
    valid_until: datetime
    fetched_at: datetime


class EvaluationOut(BaseModel):
    """Deterministic, explainable classification output."""

    level: Literal["RIESGO_ALTO", "PRECAUCION", "FAVORABLE"]
    reasons: list[str]
    disclaimer: str


class DashboardResponse(BaseModel):
    """Dashboard contract enforcing strict source separation."""

    observation: ObservationOut | None
    forecast: ForecastOut | None
    evaluation: EvaluationOut
    history: list[ObservationOut]
