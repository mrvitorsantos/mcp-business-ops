from datetime import datetime, timezone
import inspect
import json
import logging
import os
import sys
import time
from functools import wraps

_stream = sys.stderr if os.getenv("MCP_TRANSPORT", "stdio") == "stdio" else sys.stdout
logger = logging.getLogger("mcp-ops")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    _handler = logging.StreamHandler(_stream)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)


def _extract_args(func, args, kwargs) -> dict:
    try:
        bound = inspect.signature(func).bind_partial(*args, **kwargs)
        return dict(bound.arguments)
    except TypeError:
        return dict(kwargs)


def audit_log(permission: str):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            status = "success"
            error_msg = None
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                status = "error"
                error_msg = str(exc)
                raise
            finally:
                payload = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "mcp_tool_call",
                    "tool": func.__name__,
                    "permission": permission,
                    "args": _extract_args(func, args, kwargs),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                    "error": error_msg,
                }
                logger.info(json.dumps(payload, ensure_ascii=False, default=str))

        return wrapper

    return decorator
