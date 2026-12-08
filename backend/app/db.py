"""PostgreSQL access with psycopg 3. Raw SQL on purpose: the DBMS course grades the SQL."""
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

pool = ConnectionPool(
    settings.database_url,
    min_size=1,
    max_size=10,
    open=False,
    kwargs={"row_factory": dict_row, "options": "-c search_path=modelpilot,public"},
)


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    with pool.connection() as conn:
        yield conn


def fetch_all(sql: str, params: Any = None) -> list[dict]:
    with connection() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_one(sql: str, params: Any = None) -> dict | None:
    with connection() as conn:
        return conn.execute(sql, params).fetchone()


def execute_returning(sql: str, params: Any = None) -> dict | None:
    """Single-statement write; the pool commits on clean exit."""
    with connection() as conn:
        return conn.execute(sql, params).fetchone()
