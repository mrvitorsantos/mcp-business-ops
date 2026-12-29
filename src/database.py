import os
import psycopg
from psycopg.rows import DictRow, dict_row

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://mcp:mcp@localhost:5432/business_ops")


def get_conn(read_only: bool = True) -> psycopg.Connection[DictRow]:
    conn = psycopg.Connection[DictRow].connect(DATABASE_URL, row_factory=dict_row)
    conn.read_only = read_only
    return conn
