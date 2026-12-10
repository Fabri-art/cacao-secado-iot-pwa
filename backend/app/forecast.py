"""Cliente externo de pronóstico meteorológico (Open-Meteo).

Mantiene los datos externos estrictamente separados de las observaciones del
nodo IoT local.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.config import get_settings

OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_SOURCE_NAME = "Open-Meteo"
FORECAST_HORIZON_HOURS = 2


def classify_forecast_category(precip_prob_pct: int, precip_expected_mm: float) -> str:
    if precip_expected_mm > 0 or precip_prob_pct >= 60:
        return "LLUVIA_PROBABLE"
    if precip_prob_pct >= 30:
        return "NUBLADO_POSIBLE_LLUVIA"
    return "SECO_ESTABLE"


def parse_open_meteo_next_2h(
    payload: dict[str, Any],
    now_override: datetime | None = None,
) -> dict[str, Any]:
    """Extrae el resumen de pronóstico de las próximas 2 horas desde Open-Meteo."""
    settings = get_settings()
    utc_offset_seconds = int(payload.get("utc_offset_seconds", -18000))
    tz = timezone(timedelta(seconds=utc_offset_seconds))

    issued_at = now_override.astimezone(tz) if now_override is not None else datetime.now(tz)
    current_hour = issued_at.replace(minute=0, second=0, microsecond=0)
    window_end = current_hour + timedelta(hours=FORECAST_HORIZON_HOURS)

    hourly = payload.get("hourly") or {}
    times: list[str] = hourly.get("time") or []
    probs: list[int | float | None] = hourly.get("precipitation_probability") or []
    precips: list[float | int | None] = hourly.get("precipitation") or []

    if not times or len(times) != len(probs) or len(times) != len(precips):
        raise ValueError("Respuesta de Open-Meteo incompleta o malformada en bloque 'hourly'.")

    slots: list[tuple[datetime, int, float]] = []
    for raw_time, raw_prob, raw_precip in zip(times, probs, precips):
        dt = datetime.fromisoformat(raw_time)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        prob_val = int(round(raw_prob)) if raw_prob is not None else 0
        precip_val = float(raw_precip) if raw_precip is not None else 0.0
        slots.append((dt, prob_val, precip_val))

    selected = [slot for slot in slots if current_hour <= slot[0] < window_end]
    if not selected:
        # Si es fin de día (p. ej. 23:xx con forecast_days=1), tomar las últimas horas disponibles
        selected = slots[-FORECAST_HORIZON_HOURS:]

    precip_prob_pct = max(slot[1] for slot in selected)
    precip_expected_mm = round(sum(slot[2] for slot in selected), 2)
    forecast_category = classify_forecast_category(precip_prob_pct, precip_expected_mm)
    valid_until = issued_at + timedelta(hours=FORECAST_HORIZON_HOURS)

    return {
        "source_name": OPEN_METEO_SOURCE_NAME,
        "location_name": settings.open_meteo_location_name,
        "precip_prob_pct": precip_prob_pct,
        "precip_expected_mm": precip_expected_mm,
        "forecast_category": forecast_category,
        "issued_at": issued_at,
        "valid_until": valid_until,
    }


def fetch_open_meteo_forecast(timeout_seconds: float = 10.0) -> dict[str, Any]:
    """Consulta la API pública de Open-Meteo para Tarapoto, San Martín."""
    settings = get_settings()
    params = {
        "latitude": settings.open_meteo_latitude,
        "longitude": settings.open_meteo_longitude,
        "hourly": "precipitation_probability,precipitation",
        "forecast_days": 1,
        "timezone": settings.open_meteo_timezone,
    }

    with httpx.Client(timeout=timeout_seconds) as client:
        response = client.get(OPEN_METEO_BASE_URL, params=params)
        response.raise_for_status()
        raw_payload = response.json()

    return parse_open_meteo_next_2h(raw_payload)
