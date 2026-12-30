import asyncio
import datetime
import decimal

import httpx
import pytest

import database
import server


class FakeCursor:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return self._rows

    def fetchmany(self, size=None):
        return self._rows if size is None else self._rows[:size]

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConnection:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.executed = []
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, query, params=None):
        self.executed.append((query, params))
        rows = self.responses.pop(0) if self.responses else []
        return FakeCursor(rows)

    def commit(self):
        self.committed = True


def test_get_conn_sets_read_only_flag_and_timeouts(monkeypatch):
    class DummyConn:
        read_only = None

    dummy = DummyConn()
    captured = {}

    def fake_connect(dsn, **kwargs):
        captured["dsn"] = dsn
        captured["kwargs"] = kwargs
        return dummy

    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@dbhost:5432/custom")
    monkeypatch.setenv("DB_STATEMENT_TIMEOUT_MS", "3500")
    monkeypatch.setattr(database.psycopg.Connection, "connect", fake_connect)

    conn_ro = database.get_conn(read_only=True)
    assert conn_ro is dummy
    assert dummy.read_only is True
    assert captured["dsn"] == "postgresql://u:p@dbhost:5432/custom"
    assert captured["kwargs"]["connect_timeout"] == 5
    assert captured["kwargs"]["options"] == "-c statement_timeout=3500"

    conn_rw = database.get_conn(read_only=False)
    assert conn_rw is dummy
    assert dummy.read_only is False


def test_get_database_schema(monkeypatch):
    conn = FakeConnection(
        responses=[
            [
                {"table_name": "products", "column_name": "id", "data_type": "integer"},
                {"table_name": "products", "column_name": "sku", "data_type": "character varying"},
            ]
        ]
    )
    called_read_only = []

    def fake_get_conn(read_only: bool = True):
        called_read_only.append(read_only)
        return conn

    monkeypatch.setattr(server, "get_conn", fake_get_conn)

    schema = server.get_database_schema()
    assert called_read_only == [True]
    assert schema == "products.id (integer)\nproducts.sku (character varying)"


def test_run_readonly_sql_executes_select_in_readonly_mode(monkeypatch):
    conn = FakeConnection(responses=[[{"sku": "NB-001", "stock_qty": 4}]])
    called_read_only = []

    def fake_get_conn(read_only: bool = True):
        called_read_only.append(read_only)
        return conn

    monkeypatch.setattr(server, "get_conn", fake_get_conn)

    rows = server.run_readonly_sql("SELECT sku, stock_qty FROM products;")
    assert called_read_only == [True]
    assert rows == [{"sku": "NB-001", "stock_qty": 4}]


def test_run_readonly_sql_blocks_mutation_before_db_call(monkeypatch):
    def fail_if_called(read_only: bool = True):
        raise AssertionError("get_conn não deveria ser chamado para SQL inválido")

    monkeypatch.setattr(server, "get_conn", fail_if_called)

    with pytest.raises(ValueError, match="Apenas consultas SELECT são permitidas"):
        server.run_readonly_sql("DELETE FROM products;")


def test_get_low_stock_products(monkeypatch):
    expected = [{"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 4, "min_stock": 10}]
    conn = FakeConnection(responses=[expected])
    called_read_only = []

    def fake_get_conn(read_only: bool = True):
        called_read_only.append(read_only)
        return conn

    monkeypatch.setattr(server, "get_conn", fake_get_conn)

    rows = server.get_low_stock_products()
    assert called_read_only == [True]
    assert rows == expected


def test_adjust_stock_blocked_when_write_disabled(monkeypatch):
    monkeypatch.setenv("ALLOW_WRITE_TOOLS", "false")

    def fail_if_called(read_only: bool = True):
        raise AssertionError("get_conn não deveria ser chamado quando escrita está bloqueada")

    monkeypatch.setattr(server, "get_conn", fail_if_called)

    with pytest.raises(PermissionError, match="Escrita desabilitada"):
        server.adjust_stock("NB-001", 5)


def test_adjust_stock_succeeds_when_write_enabled(monkeypatch):
    monkeypatch.setenv("ALLOW_WRITE_TOOLS", "true")
    conn = FakeConnection(
        responses=[
            [{"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 4}],
            [{"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 9}],
        ]
    )
    called_read_only = []

    def fake_get_conn(read_only: bool = True):
        called_read_only.append(read_only)
        return conn

    monkeypatch.setattr(server, "get_conn", fake_get_conn)

    updated = server.adjust_stock("NB-001", 5)
    assert called_read_only == [False]
    assert conn.committed is True
    assert updated == {"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 9}


def test_adjust_stock_rejects_negative_stock(monkeypatch):
    monkeypatch.setenv("ALLOW_WRITE_TOOLS", "true")
    conn = FakeConnection(
        responses=[
            [{"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 4}],
        ]
    )
    monkeypatch.setattr(server, "get_conn", lambda read_only=True: conn)

    with pytest.raises(ValueError, match="Estoque insuficiente"):
        server.adjust_stock("NB-001", -10)

    assert conn.committed is False


def test_adjust_stock_raises_for_unknown_sku(monkeypatch):
    monkeypatch.setenv("ALLOW_WRITE_TOOLS", "true")
    conn = FakeConnection(responses=[[]])
    monkeypatch.setattr(server, "get_conn", lambda read_only=True: conn)

    with pytest.raises(ValueError, match="não encontrado"):
        server.adjust_stock("INVALID-SKU", 1)

    assert conn.committed is False


def test_get_usd_to_brl_rate_success(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"USDBRL": {"bid": "5.8250", "create_date": "2026-12-28 20:00:00"}}

    def fake_get(url, timeout):
        captured["url"] = url
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(server.httpx, "get", fake_get)

    rate = server.get_usd_to_brl_rate()
    assert captured["timeout"] == 5.0
    assert "USD-BRL" in captured["url"]
    assert rate == {"pair": "USD-BRL", "bid": 5.825, "timestamp": "2026-12-28 20:00:00"}


def test_get_usd_to_brl_rate_timeout(monkeypatch):
    def fake_get(url, timeout):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(server.httpx, "get", fake_get)

    with pytest.raises(RuntimeError, match="Timeout ao consultar a API de câmbio"):
        server.get_usd_to_brl_rate()


def test_get_usd_to_brl_rate_http_error(monkeypatch):
    def fake_get(url, timeout):
        request = httpx.Request("GET", url)
        response = httpx.Response(503, request=request)
        raise httpx.HTTPStatusError("Service Unavailable", request=request, response=response)

    monkeypatch.setattr(server.httpx, "get", fake_get)

    with pytest.raises(RuntimeError, match="Erro HTTP ao consultar a API de câmbio"):
        server.get_usd_to_brl_rate()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"USDBRL": {"bid": "5.50"}},
        {"USDBRL": {"bid": "nao-numerico", "create_date": "2026-12-28 20:00:00"}},
        ["lista-inesperada"],
    ],
)
def test_get_usd_to_brl_rate_invalid_payload(monkeypatch, payload):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    monkeypatch.setattr(server.httpx, "get", lambda url, timeout: FakeResponse())

    with pytest.raises(RuntimeError, match="Resposta inválida"):
        server.get_usd_to_brl_rate()


def test_run_readonly_sql_respects_max_rows(monkeypatch):
    monkeypatch.setenv("MAX_SQL_ROWS", "2")
    conn = FakeConnection(responses=[[{"id": 1}, {"id": 2}, {"id": 3}]])
    monkeypatch.setattr(server, "get_conn", lambda read_only=True: conn)

    rows = server.run_readonly_sql("SELECT id FROM products")
    assert rows == [{"id": 1}, {"id": 2}]


@pytest.mark.parametrize("bad_value", ["0", "-5", "abc"])
def test_invalid_max_sql_rows_raises_value_error(monkeypatch, bad_value):
    monkeypatch.setenv("MAX_SQL_ROWS", bad_value)
    with pytest.raises(ValueError, match="MAX_SQL_ROWS inválido"):
        server.get_max_sql_rows()


@pytest.mark.parametrize("bad_value", ["0", "-100", "abc"])
def test_invalid_statement_timeout_raises_value_error(monkeypatch, bad_value):
    monkeypatch.setenv("DB_STATEMENT_TIMEOUT_MS", bad_value)
    with pytest.raises(ValueError, match="DB_STATEMENT_TIMEOUT_MS inválido"):
        database.get_statement_timeout_ms()


def test_adjust_stock_zero_delta_skips_update(monkeypatch):
    monkeypatch.setenv("ALLOW_WRITE_TOOLS", " true ")
    conn = FakeConnection(
        responses=[[{"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 4}]]
    )
    monkeypatch.setattr(server, "get_conn", lambda read_only=True: conn)

    result = server.adjust_stock("NB-001", 0)
    assert result == {"sku": "NB-001", "name": 'Notebook Pro 14"', "stock_qty": 4}
    assert len(conn.executed) == 1
    assert conn.committed is False


def test_fastmcp_serializes_decimal_and_datetime(monkeypatch):
    conn = FakeConnection(
        responses=[
            [
                {
                    "sku": "NB-001",
                    "unit_price": decimal.Decimal("5200.00"),
                    "created_at": datetime.datetime(2026, 12, 28, 21, 0, 0),
                }
            ]
        ]
    )
    monkeypatch.setattr(server, "get_conn", lambda read_only=True: conn)

    result = asyncio.run(
        server.mcp.call_tool("run_readonly_sql", {"sql": "SELECT * FROM orders"})
    )
    assert isinstance(result, tuple)
    content, structured = result
    assert isinstance(content, list)
    assert isinstance(structured, dict)
    assert len(content) == 1
    assert structured["result"][0]["unit_price"] == "5200.00"
    assert structured["result"][0]["created_at"] == "2026-12-28T21:00:00"
