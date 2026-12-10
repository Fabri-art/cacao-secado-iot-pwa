from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
import httpx

from app.config import get_settings
from app.db import get_db_connection
from app.forecast import fetch_open_meteo_forecast
from app.rules import ETHICAL_DISCLAIMER, evaluate_drying_conditions
from app.schemas import (
    DashboardResponse,
    ForecastOut,
    ObservationOut,
    ReadingsBatchRequest,
    ReadingsBatchResponse,
)

settings = get_settings()

app = FastAPI(
    title="Cacao Secado IoT + PWA API",
    version="0.2.0",
    description=(
        "API de monitoreo poscosecha de secado de cacao al aire libre (San Martín, Perú). "
        f"Aviso ético: {ETHICAL_DISCLAIMER}"
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https://.*\.(amplifyapp\.com|amplify\.app)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _row_to_observation(
    row: dict[str, Any],
    *,
    now_utc: datetime,
    stale_threshold_minutes: int,
) -> ObservationOut:
    captured_at: datetime = row["captured_at"]
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=timezone.utc)
    age_minutes = round(max(0.0, (now_utc - captured_at.astimezone(timezone.utc)).total_seconds() / 60.0), 2)
    is_stale = age_minutes > stale_threshold_minutes

    return ObservationOut(
        id=row["id"],
        source_label="Nodo IoT Local",
        reading_uuid=row["reading_uuid"],
        node_id=row["node_id"],
        lot_code=row["lot_code"],
        temperature_c=float(row["temperature_c"]) if row["temperature_c"] is not None else None,
        humidity_pct=float(row["humidity_pct"]) if row["humidity_pct"] is not None else None,
        rain_mm=float(row["rain_mm"]),
        rain_tips=int(row["rain_tips"]),
        sensor_status=row["sensor_status"],
        captured_at=row["captured_at"],
        received_at=row["received_at"],
        sync_mode=row["sync_mode"],
        age_minutes=age_minutes,
        is_stale=is_stale,
    )


def _row_to_forecast(row: dict[str, Any]) -> ForecastOut:
    return ForecastOut(
        id=row["id"],
        source_name=row["source_name"],
        location_name=row["location_name"],
        precip_prob_pct=int(row["precip_prob_pct"]) if row["precip_prob_pct"] is not None else None,
        precip_expected_mm=(
            float(row["precip_expected_mm"]) if row["precip_expected_mm"] is not None else None
        ),
        forecast_category=row["forecast_category"],
        issued_at=row["issued_at"],
        valid_until=row["valid_until"],
        fetched_at=row["fetched_at"],
    )


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Basic health check endpoint for container readiness and monitoring."""
    return {
        "status": "ok",
        "service": "cacao-drying-backend",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post(
    "/api/v1/readings/batch",
    response_model=ReadingsBatchResponse,
    tags=["iot-readings"],
)
def ingest_readings_batch(payload: ReadingsBatchRequest) -> ReadingsBatchResponse:
    """Inserta un lote de lecturas del nodo IoT de forma idempotente (ON CONFLICT DO NOTHING)."""
    if not payload.readings:
        return ReadingsBatchResponse(inserted=0, duplicates_ignored=0)

    insert_sql = """
        INSERT INTO sensor_readings (
            reading_uuid,
            node_id,
            lot_code,
            temperature_c,
            humidity_pct,
            rain_mm,
            rain_tips,
            sensor_status,
            captured_at,
            sync_mode
        ) VALUES (
            %(reading_uuid)s,
            %(node_id)s,
            %(lot_code)s,
            %(temperature_c)s,
            %(humidity_pct)s,
            %(rain_mm)s,
            %(rain_tips)s,
            %(sensor_status)s,
            %(captured_at)s,
            %(sync_mode)s
        )
        ON CONFLICT (reading_uuid) DO NOTHING
    """

    inserted = 0
    with get_db_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                for reading in payload.readings:
                    cur.execute(insert_sql, reading.model_dump())
                    if cur.rowcount == 1:
                        inserted += 1

    duplicates_ignored = len(payload.readings) - inserted
    return ReadingsBatchResponse(inserted=inserted, duplicates_ignored=duplicates_ignored)


@app.post(
    "/api/v1/forecast/refresh",
    response_model=ForecastOut,
    tags=["external-forecast"],
)
def refresh_forecast() -> ForecastOut:
    """Consulta Open-Meteo (Tarapoto, San Martín), persiste el pronóstico de 2h y lo devuelve."""
    try:
        forecast_data = fetch_open_meteo_forecast()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Error al consultar el pronóstico externo de Open-Meteo: {exc}",
        ) from exc

    insert_sql = """
        INSERT INTO weather_forecasts (
            source_name,
            location_name,
            precip_prob_pct,
            precip_expected_mm,
            forecast_category,
            issued_at,
            valid_until
        ) VALUES (
            %(source_name)s,
            %(location_name)s,
            %(precip_prob_pct)s,
            %(precip_expected_mm)s,
            %(forecast_category)s,
            %(issued_at)s,
            %(valid_until)s
        )
        RETURNING
            id,
            source_name,
            location_name,
            precip_prob_pct,
            precip_expected_mm,
            forecast_category,
            issued_at,
            valid_until,
            fetched_at
    """

    with get_db_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(insert_sql, forecast_data)
                row = cur.fetchone()

    assert row is not None
    return _row_to_forecast(row)


@app.get(
    "/api/v1/dashboard",
    response_model=DashboardResponse,
    tags=["dashboard"],
)
def get_dashboard() -> DashboardResponse:
    """Devuelve observación local IoT, pronóstico externo, evaluación explicable e historial (24)."""
    active_settings = get_settings()
    now_utc = datetime.now(timezone.utc)

    latest_reading_sql = """
        SELECT
            id, reading_uuid, node_id, lot_code, temperature_c, humidity_pct,
            rain_mm, rain_tips, sensor_status, captured_at, received_at, sync_mode
        FROM sensor_readings
        ORDER BY captured_at DESC, id DESC
        LIMIT 1
    """

    latest_valid_forecast_sql = """
        SELECT
            id, source_name, location_name, precip_prob_pct, precip_expected_mm,
            forecast_category, issued_at, valid_until, fetched_at
        FROM weather_forecasts
        WHERE valid_until >= NOW()
        ORDER BY issued_at DESC, id DESC
        LIMIT 1
    """

    history_sql = """
        SELECT *
        FROM (
            SELECT
                id, reading_uuid, node_id, lot_code, temperature_c, humidity_pct,
                rain_mm, rain_tips, sensor_status, captured_at, received_at, sync_mode
            FROM sensor_readings
            ORDER BY captured_at DESC, id DESC
            LIMIT 24
        ) AS recent_readings
        ORDER BY captured_at ASC, id ASC
    """

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(latest_reading_sql)
            latest_obs_row = cur.fetchone()

            cur.execute(latest_valid_forecast_sql)
            latest_forecast_row = cur.fetchone()

            cur.execute(history_sql)
            history_rows = cur.fetchall()

    observation = (
        _row_to_observation(
            latest_obs_row,
            now_utc=now_utc,
            stale_threshold_minutes=active_settings.stale_data_threshold_minutes,
        )
        if latest_obs_row is not None
        else None
    )

    forecast = _row_to_forecast(latest_forecast_row) if latest_forecast_row is not None else None

    evaluation = evaluate_drying_conditions(
        temperature_c=observation.temperature_c if observation else None,
        humidity_pct=observation.humidity_pct if observation else None,
        rain_mm=observation.rain_mm if observation else None,
        precip_prob_pct=forecast.precip_prob_pct if forecast else None,
    )

    history = [
        _row_to_observation(
            row,
            now_utc=now_utc,
            stale_threshold_minutes=active_settings.stale_data_threshold_minutes,
        )
        for row in history_rows
    ]

    return DashboardResponse(
        observation=observation,
        forecast=forecast,
        evaluation=evaluation,
        history=history,
    )
