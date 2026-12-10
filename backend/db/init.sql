-- =============================================================================
-- Cacao Secado PWA (UPeU - San Martín, Perú)
-- Esquema inicial de base de datos PostgreSQL 16
--
-- REGLA ARQUITECTÓNICA OBLIGATORIA (Separación de fuentes):
--   1. `sensor_readings` almacena EXCLUSIVAMENTE observaciones locales del
--      nodo IoT ESP32 (temperatura, humedad, lluvia observada).
--   2. `weather_forecasts` almacena EXCLUSIVAMENTE pronósticos externos
--      (p. ej., Open-Meteo).
--   Prohibido mezclar ambas fuentes en una misma tabla o registro.
--
-- REGLA DE IDEMPOTENCIA:
--   Toda inserción en `sensor_readings` debe utilizar `reading_uuid` con
--   `ON CONFLICT (reading_uuid) DO NOTHING` para garantizar cero duplicados
--   en reintentos y sincronización offline-first.
-- =============================================================================

CREATE TABLE IF NOT EXISTS sensor_readings (
    id BIGSERIAL PRIMARY KEY,
    reading_uuid UUID NOT NULL UNIQUE,
    node_id VARCHAR(50) NOT NULL,
    lot_code VARCHAR(50),
    temperature_c NUMERIC(5,2),
    humidity_pct NUMERIC(5,2),
    rain_mm NUMERIC(6,2) NOT NULL DEFAULT 0.00,
    rain_tips INTEGER NOT NULL DEFAULT 0,
    sensor_status VARCHAR(20) NOT NULL DEFAULT 'OK',
    captured_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sync_mode VARCHAR(20) NOT NULL DEFAULT 'ONLINE'
);

CREATE INDEX IF NOT EXISTS idx_sensor_readings_node_captured
    ON sensor_readings (node_id, captured_at DESC);

CREATE INDEX IF NOT EXISTS idx_sensor_readings_captured_at
    ON sensor_readings (captured_at DESC);

COMMENT ON TABLE sensor_readings IS
    'Observaciones locales crudas del Nodo IoT Local (ESP32). Separada estrictamente de pronósticos externos.';
COMMENT ON COLUMN sensor_readings.reading_uuid IS
    'UUID único generado por el nodo IoT para inserciones idempotentes (ON CONFLICT DO NOTHING).';
COMMENT ON COLUMN sensor_readings.captured_at IS
    'Marca temporal exacta de captura en el nodo IoT (usada para trazabilidad y detección de datos antiguos > 45 min).';


CREATE TABLE IF NOT EXISTS weather_forecasts (
    id BIGSERIAL PRIMARY KEY,
    source_name VARCHAR(50) NOT NULL,
    location_name VARCHAR(100) NOT NULL,
    precip_prob_pct INTEGER,
    precip_expected_mm NUMERIC(6,2),
    forecast_category VARCHAR(30),
    issued_at TIMESTAMPTZ NOT NULL,
    valid_until TIMESTAMPTZ NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_weather_forecasts_location_issued
    ON weather_forecasts (location_name, issued_at DESC);

CREATE INDEX IF NOT EXISTS idx_weather_forecasts_valid_until
    ON weather_forecasts (valid_until DESC);

COMMENT ON TABLE weather_forecasts IS
    'Pronósticos meteorológicos externos (p. ej., Open-Meteo). Separada estrictamente de observaciones locales IoT.';
COMMENT ON COLUMN weather_forecasts.issued_at IS
    'Marca temporal exacta de emisión del pronóstico externo para trazabilidad obligatoria.';
