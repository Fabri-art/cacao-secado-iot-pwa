from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.db import get_db_connection
from app.forecast import parse_open_meteo_next_2h
from app.main import app
from app.rules import (
    ETHICAL_DISCLAIMER,
    REASON_FAVORABLE,
    REASON_FORECAST_HIGH_RAIN_PROB,
    REASON_HUMIDITY_CRITICAL,
    REASON_NO_LOCAL_DATA,
    REASON_RAIN_OBSERVED,
    REASON_SUBOPTIMAL_DRYING,
    REASON_TEMP_EXCESSIVE,
    evaluate_drying_conditions,
)

client = TestClient(app)


# =============================================================================
# 1. Pruebas unitarias del motor de reglas determinista y explicable
# =============================================================================


def test_rules_high_risk_rain_observed() -> None:
    res = evaluate_drying_conditions(
        temperature_c=29.0, humidity_pct=60.0, rain_mm=0.4, precip_prob_pct=20
    )
    assert res.level == "RIESGO_ALTO"
    assert REASON_RAIN_OBSERVED in res.reasons
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_high_risk_critical_humidity() -> None:
    res = evaluate_drying_conditions(
        temperature_c=30.0, humidity_pct=84.5, rain_mm=0.0, precip_prob_pct=15
    )
    assert res.level == "RIESGO_ALTO"
    assert REASON_HUMIDITY_CRITICAL in res.reasons
    assert REASON_SUBOPTIMAL_DRYING not in res.reasons
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_high_risk_excessive_temperature() -> None:
    res = evaluate_drying_conditions(
        temperature_c=37.2, humidity_pct=50.0, rain_mm=0.0, precip_prob_pct=10
    )
    assert res.level == "RIESGO_ALTO"
    assert REASON_TEMP_EXCESSIVE in res.reasons
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_high_risk_combines_multiple_reasons() -> None:
    res = evaluate_drying_conditions(
        temperature_c=38.0, humidity_pct=85.0, rain_mm=1.2, precip_prob_pct=75
    )
    assert res.level == "RIESGO_ALTO"
    assert REASON_RAIN_OBSERVED in res.reasons
    assert REASON_HUMIDITY_CRITICAL in res.reasons
    assert REASON_TEMP_EXCESSIVE in res.reasons
    assert REASON_FORECAST_HIGH_RAIN_PROB in res.reasons
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_caution_external_forecast_probability() -> None:
    res = evaluate_drying_conditions(
        temperature_c=30.0, humidity_pct=58.0, rain_mm=0.0, precip_prob_pct=60
    )
    assert res.level == "PRECAUCION"
    assert res.reasons == [REASON_FORECAST_HIGH_RAIN_PROB]
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_caution_suboptimal_humidity() -> None:
    res = evaluate_drying_conditions(
        temperature_c=30.0, humidity_pct=70.0, rain_mm=0.0, precip_prob_pct=20
    )
    assert res.level == "PRECAUCION"
    assert res.reasons == [REASON_SUBOPTIMAL_DRYING]
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_caution_low_temperature() -> None:
    res = evaluate_drying_conditions(
        temperature_c=22.5, humidity_pct=55.0, rain_mm=0.0, precip_prob_pct=10
    )
    assert res.level == "PRECAUCION"
    assert res.reasons == [REASON_SUBOPTIMAL_DRYING]
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_caution_when_no_local_data() -> None:
    res = evaluate_drying_conditions(
        temperature_c=None, humidity_pct=None, rain_mm=None, precip_prob_pct=None
    )
    assert res.level == "PRECAUCION"
    assert REASON_NO_LOCAL_DATA in res.reasons
    assert res.disclaimer == ETHICAL_DISCLAIMER


def test_rules_favorable() -> None:
    res = evaluate_drying_conditions(
        temperature_c=31.0, humidity_pct=56.0, rain_mm=0.0, precip_prob_pct=25
    )
    assert res.level == "FAVORABLE"
    assert res.reasons == [REASON_FAVORABLE]
    assert res.disclaimer == ETHICAL_DISCLAIMER


# =============================================================================
# 2. Parsing del pronóstico de Open-Meteo (próximas 2 horas)
# =============================================================================


def test_parse_open_meteo_next_2h_window() -> None:
    tz_lima = timezone(timedelta(hours=-5))
    fake_now = datetime(2026, 12, 4, 14, 20, tzinfo=tz_lima)
    sample_payload = {
        "utc_offset_seconds": -18000,
        "hourly": {
            "time": [
                "2026-12-04T13:00",
                "2026-12-04T14:00",
                "2026-12-04T15:00",
                "2026-12-04T16:00",
            ],
            "precipitation_probability": [10, 45, 70, 90],
            "precipitation": [0.0, 0.4, 1.1, 3.5],
        },
    }

    parsed = parse_open_meteo_next_2h(sample_payload, now_override=fake_now)
    assert parsed["source_name"] == "Open-Meteo"
    assert parsed["precip_prob_pct"] == 70
    assert parsed["precip_expected_mm"] == 1.5
    assert parsed["forecast_category"] == "LLUVIA_PROBABLE"
    assert parsed["issued_at"] == fake_now
    assert parsed["valid_until"] == fake_now + timedelta(hours=2)


# =============================================================================
# 3. Pruebas de integración contra PostgreSQL real
# =============================================================================


@pytest.fixture()
def clean_test_tables():
    """Garantiza aislamiento limpiando filas de prueba en PostgreSQL antes y después."""
    with get_db_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("DELETE FROM sensor_readings WHERE node_id LIKE 'TEST-NODE-%'")
                cur.execute("DELETE FROM weather_forecasts WHERE location_name LIKE 'TEST-%'")
    yield
    with get_db_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("DELETE FROM sensor_readings WHERE node_id LIKE 'TEST-NODE-%'")
                cur.execute("DELETE FROM weather_forecasts WHERE location_name LIKE 'TEST-%'")


def test_readings_batch_idempotency_against_postgres(clean_test_tables) -> None:
    now = datetime.now(timezone.utc)
    uuids = [str(uuid4()) for _ in range(3)]
    batch = {
        "readings": [
            {
                "reading_uuid": uuids[i],
                "node_id": "TEST-NODE-IDEMPOTENCY",
                "lot_code": "LOTE-QA-01",
                "temperature_c": 30.5 + i,
                "humidity_pct": 58.0,
                "rain_mm": 0.0,
                "rain_tips": 0,
                "sensor_status": "OK",
                "captured_at": (now - timedelta(minutes=10 - i)).isoformat(),
                "sync_mode": "OFFLINE_BUFFER",
            }
            for i in range(3)
        ]
    }

    # Primer envío: inserta los 3 registros
    first_resp = client.post("/api/v1/readings/batch", json=batch)
    assert first_resp.status_code == 200
    assert first_resp.json() == {"inserted": 3, "duplicates_ignored": 0}

    # Segundo envío idéntico: ignora todos los duplicados sin fallar
    second_resp = client.post("/api/v1/readings/batch", json=batch)
    assert second_resp.status_code == 200
    assert second_resp.json() == {"inserted": 0, "duplicates_ignored": 3}

    # Tercer envío mixto (1 duplicado + 1 nuevo)
    extra_uuid = str(uuid4())
    mixed_batch = {
        "readings": [
            batch["readings"][0],
            {
                **batch["readings"][0],
                "reading_uuid": extra_uuid,
                "captured_at": now.isoformat(),
                "sync_mode": "ONLINE",
            },
        ]
    }
    mixed_resp = client.post("/api/v1/readings/batch", json=mixed_batch)
    assert mixed_resp.status_code == 200
    assert mixed_resp.json() == {"inserted": 1, "duplicates_ignored": 1}

    # Verificación directa en PostgreSQL: exactamente 4 filas, cero duplicados
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS total FROM sensor_readings WHERE reading_uuid = ANY(%s::uuid[])",
                (uuids + [extra_uuid],),
            )
            row = cur.fetchone()
            assert row is not None
            assert row["total"] == 4


def test_dashboard_strict_separation_and_chronological_history(
    clean_test_tables, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.now(timezone.utc)

    # 1. Insertar 26 lecturas locales para comprobar límite 24 y orden cronológico ascendente
    #    (la lectura más reciente en `now` garantiza precedencia frente a lecturas previas en BD)
    readings = [
        {
            "reading_uuid": str(uuid4()),
            "node_id": "TEST-NODE-DASHBOARD",
            "lot_code": "LOTE-QA-02",
            "temperature_c": 31.0,
            "humidity_pct": 57.0,
            "rain_mm": 0.0,
            "rain_tips": 0,
            "sensor_status": "OK",
            "captured_at": (now - timedelta(seconds=25 - i)).isoformat(),
            "sync_mode": "ONLINE",
        }
        for i in range(26)
    ]
    ingest_resp = client.post("/api/v1/readings/batch", json={"readings": readings})
    assert ingest_resp.status_code == 200
    assert ingest_resp.json()["inserted"] == 26

    # 2. Insertar pronóstico externo vía POST /api/v1/forecast/refresh (mock determinista)
    issued_at = now
    valid_until = now + timedelta(hours=2)
    monkeypatch.setattr(
        "app.main.fetch_open_meteo_forecast",
        lambda: {
            "source_name": "Open-Meteo",
            "location_name": "TEST-Tarapoto, San Martín, Perú",
            "precip_prob_pct": 68,
            "precip_expected_mm": 1.2,
            "forecast_category": "LLUVIA_PROBABLE",
            "issued_at": issued_at,
            "valid_until": valid_until,
        },
    )
    forecast_resp = client.post("/api/v1/forecast/refresh")
    assert forecast_resp.status_code == 200
    forecast_created = forecast_resp.json()
    assert forecast_created["source_name"] == "Open-Meteo"
    assert forecast_created["precip_prob_pct"] == 68

    # 3. Consultar GET /api/v1/dashboard y verificar separación estricta de fuentes
    dash_resp = client.get("/api/v1/dashboard")
    assert dash_resp.status_code == 200
    data = dash_resp.json()

    assert set(data.keys()) == {"observation", "forecast", "evaluation", "history"}

    obs = data["observation"]
    fc = data["forecast"]
    ev = data["evaluation"]
    history = data["history"]

    assert obs is not None
    assert fc is not None

    # Observación local: campos IoT + trazabilidad, CERO campos de pronóstico externo
    assert obs["source_label"] == "Nodo IoT Local"
    assert obs["node_id"] == "TEST-NODE-DASHBOARD"
    assert obs["lot_code"] == "LOTE-QA-02"
    assert obs["is_stale"] is False
    for forbidden_forecast_key in (
        "precip_prob_pct",
        "precip_expected_mm",
        "forecast_category",
        "issued_at",
        "valid_until",
    ):
        assert forbidden_forecast_key not in obs

    # Pronóstico externo: campos Open-Meteo + trazabilidad, CERO campos de nodo IoT
    assert fc["source_name"] == "Open-Meteo"
    assert fc["location_name"] == "TEST-Tarapoto, San Martín, Perú"
    assert fc["precip_prob_pct"] == 68
    for forbidden_iot_key in (
        "reading_uuid",
        "node_id",
        "lot_code",
        "temperature_c",
        "humidity_pct",
        "rain_mm",
        "rain_tips",
        "captured_at",
        "sync_mode",
    ):
        assert forbidden_iot_key not in fc

    # Evaluación explicable: lluvia 0, hum 57, temp 31, pero precip_prob_pct 68 -> PRECAUCION
    assert ev["level"] == "PRECAUCION"
    assert REASON_FORECAST_HIGH_RAIN_PROB in ev["reasons"]
    assert ev["disclaimer"] == ETHICAL_DISCLAIMER

    # Historial: exactamente las últimas 24 lecturas ordenadas cronológicamente (ascendente)
    assert len(history) == 24
    timestamps = [datetime.fromisoformat(item["captured_at"]) for item in history]
    assert timestamps == sorted(timestamps)
    assert history[-1]["reading_uuid"] == obs["reading_uuid"]


def test_cors_headers_for_frontend_dev_and_preview_origins() -> None:
    for origin in (
        "http://localhost:5173",
        "http://localhost:4173",
        "https://cacao-secado-iot-pwa.amplifyapp.com",
        "https://p3jvd5k3ks--cacao-secado-iot-pwa.amplify.app",
    ):
        resp = client.options(
            "/api/v1/dashboard",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == origin

    blocked = client.options(
        "/api/v1/dashboard",
        headers={
            "Origin": "https://unauthorized.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None


def test_observation_stale_detection_over_45_minutes() -> None:
    from app.main import _row_to_observation

    now = datetime.now(timezone.utc)
    base_row = {
        "id": 1,
        "reading_uuid": uuid4(),
        "node_id": "TEST-NODE-STALE",
        "lot_code": "LOTE-STALE",
        "temperature_c": 30.0,
        "humidity_pct": 55.0,
        "rain_mm": 0.0,
        "rain_tips": 0,
        "sensor_status": "OK",
        "received_at": now,
        "sync_mode": "ONLINE",
    }

    fresh = _row_to_observation(
        {**base_row, "captured_at": now - timedelta(minutes=10)},
        now_utc=now,
        stale_threshold_minutes=45,
    )
    assert fresh.is_stale is False
    assert fresh.age_minutes is not None and fresh.age_minutes < 45

    stale = _row_to_observation(
        {**base_row, "captured_at": now - timedelta(minutes=46)},
        now_utc=now,
        stale_threshold_minutes=45,
    )
    assert stale.is_stale is True
    assert stale.age_minutes is not None and stale.age_minutes > 45

