from datetime import datetime
import decimal
import json
import logging

import pytest

import logger as app_logger
from logger import audit_log


def test_audit_log_success_captures_positional_and_keyword_args(caplog):
    @audit_log(permission="read")
    def sample_tool(sql: str, limit: int = 10):
        return [{"ok": True}]

    with caplog.at_level(logging.INFO, logger="mcp-ops"):
        result = sample_tool("SELECT 1", limit=5)

    assert result == [{"ok": True}]
    assert len(caplog.records) == 1
    payload = json.loads(caplog.records[0].message)

    assert payload["event"] == "mcp_tool_call"
    assert datetime.fromisoformat(payload["timestamp"]).tzinfo is not None
    assert payload["tool"] == "sample_tool"
    assert payload["permission"] == "read"
    assert payload["args"] == {"sql": "SELECT 1", "limit": 5}
    assert payload["status"] == "success"
    assert isinstance(payload["duration_ms"], (int, float))
    assert payload["duration_ms"] >= 0
    assert payload["error"] is None


def test_audit_log_error_records_exception_and_reraises(caplog):
    @audit_log(permission="write")
    def failing_tool(sku: str, delta: int):
        raise PermissionError("Escrita desabilitada.")

    with caplog.at_level(logging.INFO, logger="mcp-ops"):
        with pytest.raises(PermissionError, match="Escrita desabilitada"):
            failing_tool("NB-001", -2)

    assert len(caplog.records) == 1
    payload = json.loads(caplog.records[0].message)

    assert payload["event"] == "mcp_tool_call"
    assert payload["tool"] == "failing_tool"
    assert payload["permission"] == "write"
    assert payload["args"] == {"sku": "NB-001", "delta": -2}
    assert payload["status"] == "error"
    assert isinstance(payload["duration_ms"], (int, float))
    assert payload["error"] == "Escrita desabilitada."


def test_audit_log_handles_non_json_serializable_args(caplog):
    @audit_log(permission="read")
    def tool_with_decimal(amount: decimal.Decimal):
        return {"ok": True}

    with caplog.at_level(logging.INFO, logger="mcp-ops"):
        result = tool_with_decimal(decimal.Decimal("12.34"))

    assert result == {"ok": True}
    assert len(caplog.records) == 1
    payload = json.loads(caplog.records[0].message)
    assert payload["args"] == {"amount": "12.34"}
    assert payload["status"] == "success"
    assert payload["error"] is None


def test_logger_has_dedicated_handler_and_no_propagation():
    assert len(app_logger.logger.handlers) >= 1
    assert app_logger.logger.propagate is False
