from collections.abc import Generator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings


@contextmanager
def get_db_connection() -> Generator[psycopg.Connection, None, None]:
    """Open a psycopg v3 PostgreSQL connection returning dict rows."""
    settings = get_settings()
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        yield conn
