from functools import lru_cache
import os

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


class Settings(BaseModel):
    app_env: str = "development"
    database_url: str
    stale_data_threshold_minutes: int = 45
    open_meteo_latitude: float = -6.4825
    open_meteo_longitude: float = -76.3725
    open_meteo_location_name: str = "Tarapoto, San Martín, Perú"
    open_meteo_timezone: str = "America/Lima"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:4173"]


def _build_database_url() -> str:
    explicit_url = os.getenv("DATABASE_URL")
    if explicit_url:
        return explicit_url

    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD", "postgres")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db = os.getenv("POSTGRES_DB", "cacao_drying")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    raw_cors = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:4173,https://cacao-secado-iot-pwa.amplifyapp.com",
    )
    cors_list = [origin.strip().rstrip("/") for origin in raw_cors.split(",") if origin.strip()]

    return Settings(
        app_env=os.getenv("APP_ENV", "development"),
        database_url=_build_database_url(),
        stale_data_threshold_minutes=int(os.getenv("STALE_DATA_THRESHOLD_MINUTES", "45")),
        open_meteo_latitude=float(os.getenv("OPEN_METEO_LATITUDE", "-6.4825")),
        open_meteo_longitude=float(os.getenv("OPEN_METEO_LONGITUDE", "-76.3725")),
        open_meteo_location_name=os.getenv(
            "OPEN_METEO_LOCATION_NAME", "Tarapoto, San Martín, Perú"
        ),
        open_meteo_timezone=os.getenv("OPEN_METEO_TIMEZONE", "America/Lima"),
        cors_origins=cors_list,
    )
