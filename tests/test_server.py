import httpx
import pytest

import database
import server


class FakeCursor:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return self._rows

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


def test_get_conn_sets_read_only_flag(monkeypatch):
    class DummyConn:
        read_only = None

    dummy = DummyConn()
    monkeypatch.setattr(database.psycopg.Connection, "connect", lambda dsn, row_factory=None: dummy)

    conn_ro = database.get_conn(read_only=True)
    assert conn_ro is dummy
    assert dummy.read_only is True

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
