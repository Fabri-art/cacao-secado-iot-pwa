from pathlib import Path
import re

from fastapi.testclient import TestClient
import yaml

from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
INIT_SQL_PATH = BACKEND_DIR / "db" / "init.sql"
COMPOSE_PATH = ROOT_DIR / "docker-compose.yml"
ENV_EXAMPLE_PATH = ROOT_DIR / ".env.example"


def _extract_table_block(sql: str, table_name: str) -> str:
    pattern = rf"CREATE TABLE IF NOT EXISTS {table_name}\s*\((.*?)\);"
    match = re.search(pattern, sql, flags=re.IGNORECASE | re.DOTALL)
    assert match is not None, f"Table {table_name} not found in init.sql"
    return match.group(1)


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "cacao-drying-backend"
    assert "timestamp" in payload


def test_core_routes_registered() -> None:
    user_routes = {
        route.path
        for route in app.routes
        if not route.path.startswith(("/openapi.json", "/docs", "/redoc"))
    }
    assert "/health" in user_routes
    assert "/api/v1/readings/batch" in user_routes
    assert "/api/v1/forecast/refresh" in user_routes
    assert "/api/v1/dashboard" in user_routes


def test_init_sql_strictly_separates_sensor_readings_and_weather_forecasts() -> None:
    sql = INIT_SQL_PATH.read_text(encoding="utf-8")

    sensor_block = _extract_table_block(sql, "sensor_readings")
    forecast_block = _extract_table_block(sql, "weather_forecasts")

    expected_sensor_columns = [
        "id BIGSERIAL PRIMARY KEY",
        "reading_uuid UUID NOT NULL UNIQUE",
        "node_id VARCHAR(50) NOT NULL",
        "lot_code VARCHAR(50)",
        "temperature_c NUMERIC(5,2)",
        "humidity_pct NUMERIC(5,2)",
        "rain_mm NUMERIC(6,2) NOT NULL DEFAULT 0.00",
        "rain_tips INTEGER NOT NULL DEFAULT 0",
        "sensor_status VARCHAR(20) NOT NULL DEFAULT 'OK'",
        "captured_at TIMESTAMPTZ NOT NULL",
        "received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
        "sync_mode VARCHAR(20) NOT NULL DEFAULT 'ONLINE'",
    ]
    for col_def in expected_sensor_columns:
        assert col_def in sensor_block, f"Missing column definition in sensor_readings: {col_def}"

    expected_forecast_columns = [
        "id BIGSERIAL PRIMARY KEY",
        "source_name VARCHAR(50) NOT NULL",
        "location_name VARCHAR(100) NOT NULL",
        "precip_prob_pct INTEGER",
        "precip_expected_mm NUMERIC(6,2)",
        "forecast_category VARCHAR(30)",
        "issued_at TIMESTAMPTZ NOT NULL",
        "valid_until TIMESTAMPTZ NOT NULL",
        "fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()",
    ]
    for col_def in expected_forecast_columns:
        assert col_def in forecast_block, f"Missing column definition in weather_forecasts: {col_def}"

    # Verify strict separation: no forecast columns in sensor_readings, no IoT columns in weather_forecasts
    assert "precip_prob_pct" not in sensor_block
    assert "forecast_category" not in sensor_block
    assert "weather_forecasts" not in sensor_block
    assert "reading_uuid" not in forecast_block
    assert "node_id" not in forecast_block
    assert "sensor_readings" not in forecast_block


def test_project_structure_and_docker_compose() -> None:
    if not COMPOSE_PATH.exists():
        # When running inside the container where only ./backend is mounted at /app
        return

    assert (ROOT_DIR / "backend").is_dir()
    assert (ROOT_DIR / "frontend").is_dir()
    assert (ROOT_DIR / "simulator").is_dir()
    assert ENV_EXAMPLE_PATH.is_file()

    compose = yaml.safe_load(COMPOSE_PATH.read_text(encoding="utf-8"))
    services = compose["services"]

    db = services["db"]
    assert db["image"] == "postgres:16-alpine"
    assert "healthcheck" in db
    assert any("5432" in str(p) and str(p).endswith(":5432") for p in db["ports"])
    assert any("/docker-entrypoint-initdb.d/" in str(v) and "backend/db/init.sql" in str(v) for v in db["volumes"])
    assert "cacao_drying" in str(db["environment"]["POSTGRES_DB"])
    assert "postgres" in str(db["environment"]["POSTGRES_USER"])
    assert "postgres" in str(db["environment"]["POSTGRES_PASSWORD"])

    backend = services["backend"]
    assert any("8000" in str(p) and str(p).endswith(":8000") for p in backend["ports"])
    assert "uvicorn" in backend["command"]
    assert "--reload" in backend["command"]
