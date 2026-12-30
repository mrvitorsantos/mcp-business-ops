import os
from typing import Literal, LiteralString, cast

from dotenv import load_dotenv
import httpx
from mcp.server.fastmcp import FastMCP

load_dotenv()

from database import get_conn
from logger import audit_log
from security import validate_readonly_sql

def _get_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} inválido: {raw!r}. Use um inteiro positivo.") from exc
    if value <= 0:
        raise ValueError(f"{name} inválido: {value}. Use um inteiro positivo.")
    return value


MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1")
MCP_PORT = _get_positive_int_env("MCP_PORT", 8000)

mcp = FastMCP("business-ops-mcp", host=MCP_HOST, port=MCP_PORT)


def is_write_allowed() -> bool:
    return os.getenv("ALLOW_WRITE_TOOLS", "false").strip().lower() == "true"


def get_max_sql_rows() -> int:
    return _get_positive_int_env("MAX_SQL_ROWS", 100)


@mcp.resource("db://schema")
def get_database_schema() -> str:
    """Retorna o schema das tabelas públicas para orientar o LLM."""
    query = """
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position;
    """
    with get_conn(read_only=True) as conn:
        rows = conn.execute(query).fetchall()
    return "\n".join(f"{r['table_name']}.{r['column_name']} ({r['data_type']})" for r in rows)


@mcp.tool()
@audit_log(permission="read")
def run_readonly_sql(sql: str) -> list[dict]:
    """Executa uma consulta SELECT segura (somente leitura) no banco operacional."""
    validate_readonly_sql(sql)
    with get_conn(read_only=True) as conn:
        return conn.execute(cast(LiteralString, sql)).fetchmany(get_max_sql_rows())


@mcp.tool()
@audit_log(permission="read")
def get_low_stock_products() -> list[dict]:
    """Lista produtos com estoque atual abaixo do estoque mínimo."""
    with get_conn(read_only=True) as conn:
        return conn.execute(
            "SELECT sku, name, stock_qty, min_stock FROM products WHERE stock_qty < min_stock"
        ).fetchall()


@mcp.tool()
@audit_log(permission="write")
def adjust_stock(sku: str, delta: int) -> dict:
    """Ajusta o estoque de um produto (bloqueado por padrão sem ALLOW_WRITE_TOOLS=true)."""
    if not is_write_allowed():
        raise PermissionError("Escrita desabilitada. Defina ALLOW_WRITE_TOOLS=true para liberar.")
    with get_conn(read_only=False) as conn:
        current = conn.execute(
            "SELECT sku, name, stock_qty FROM products WHERE sku = %s FOR UPDATE",
            (sku,),
        ).fetchone()
        if not current:
            raise ValueError(f"SKU '{sku}' não encontrado.")
        if delta == 0:
            return current
        new_qty = current["stock_qty"] + delta
        if new_qty < 0:
            raise ValueError(
                f"Estoque insuficiente para SKU '{sku}': saldo atual ({current['stock_qty']}) não permite ajuste de {delta}."
            )
        row = conn.execute(
            "UPDATE products SET stock_qty = stock_qty + %s WHERE sku = %s RETURNING sku, name, stock_qty",
            (delta, sku),
        ).fetchone()
        if not row:
            raise ValueError(f"SKU '{sku}' não encontrado.")
        conn.commit()
        return row


@mcp.tool()
@audit_log(permission="external_api")
def get_usd_to_brl_rate() -> dict:
    """Consulta a cotação atual USD/BRL via API REST externa para precificação."""
    try:
        resp = httpx.get("https://economia.awesomeapi.com.br/json/last/USD-BRL", timeout=5.0)
        resp.raise_for_status()
        data = resp.json()["USDBRL"]
        return {"pair": "USD-BRL", "bid": float(data["bid"]), "timestamp": data["create_date"]}
    except httpx.TimeoutException as exc:
        raise RuntimeError("Timeout ao consultar a API de câmbio USD/BRL (limite de 5s).") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Erro HTTP ao consultar a API de câmbio USD/BRL: {exc}") from exc
    except (KeyError, ValueError, TypeError) as exc:
        raise RuntimeError("Resposta inválida recebida da API de câmbio USD/BRL.") from exc


if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    if transport not in ("stdio", "sse", "streamable-http"):
        raise ValueError(f"MCP_TRANSPORT inválido: {transport!r}")
    mcp.run(transport=cast(Literal["stdio", "sse", "streamable-http"], transport))
