import os
import psycopg
from psycopg.rows import DictRow, dict_row

DEFAULT_DATABASE_URL = "postgresql://mcp:mcp@localhost:5432/business_ops"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


def get_conn(read_only: bool = True) -> psycopg.Connection[DictRow]:
    statement_timeout_ms = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "5000"))
    conn = psycopg.Connection[DictRow].connect(
        get_database_url(),
        row_factory=dict_row,
        connect_timeout=5,
        options=f"-c statement_timeout={statement_timeout_ms}",
    )
    conn.read_only = read_only
    return conn
