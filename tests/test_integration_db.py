from concurrent.futures import ThreadPoolExecutor
import os

import psycopg
import pytest

import database
import server

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_INTEGRATION_TESTS") != "1",
    reason="Defina RUN_INTEGRATION_TESTS=1 com PostgreSQL ativo (docker compose up db -d).",
)


def test_postgres_enforces_read_only_transaction():
    with database.get_conn(read_only=True) as conn:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute("DELETE FROM products WHERE sku = 'NB-001'")


def test_postgres_enforces_statement_timeout(monkeypatch):
    monkeypatch.setenv("DB_STATEMENT_TIMEOUT_MS", "200")
    with pytest.raises(psycopg.errors.QueryCanceled):
        server.run_readonly_sql("SELECT pg_sleep(1)")


def test_adjust_stock_concurrent_prevents_negative_balance(monkeypatch):
    monkeypatch.setenv("ALLOW_WRITE_TOOLS", "true")
    with database.get_conn(read_only=False) as conn:
        conn.execute("UPDATE products SET stock_qty = 4 WHERE sku = 'NB-001'")
        conn.commit()

    def attempt():
        return server.adjust_stock("NB-001", -3)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt), pool.submit(attempt)]
        results, errors = [], []
        for future in futures:
            try:
                results.append(future.result())
            except ValueError as exc:
                errors.append(exc)

    assert len(results) == 1
    assert results[0]["stock_qty"] == 1
    assert len(errors) == 1
    assert "Estoque insuficiente" in str(errors[0])
