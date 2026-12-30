import pytest

from security import validate_readonly_sql


@pytest.mark.parametrize(
    "query",
    [
        "SELECT id, name FROM products WHERE stock_qty > 0;",
        "  select * from orders limit 5  ",
        "SELECT COUNT(*) FROM products",
        "WITH low AS (SELECT * FROM products WHERE stock_qty < min_stock) SELECT * FROM low;",
        "-- consulta analítica\nSELECT * FROM products",
        "/* bloco */ SELECT * FROM orders",
        "SELECT * FROM products WHERE name = 'item;especial'",
        "SELECT 1; -- comentário final",
        "-- comentário com ' aspas soltas\nSELECT * FROM products",
        "SELECT $$texto;com;ponto_e_virgula$$ AS note;",
        "SELECT $tag$DELETE FROM products$tag$ AS literal;",
    ],
)
def test_valid_select_queries(query):
    validate_readonly_sql(query)


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM products WHERE id = 1;",
        "DROP TABLE products;",
        "UPDATE products SET stock_qty = 0;",
        "INSERT INTO products (sku, name, stock_qty, min_stock, unit_price) VALUES ('X', 'Y', 1, 1, 1);",
        "TRUNCATE TABLE orders;",
        "WITH d AS (DELETE FROM products RETURNING *) SELECT * FROM d;",
        "SELECT * INTO temp_products FROM products;",
        "SELECT * FROM products FOR UPDATE;",
        "DO $$ BEGIN DELETE FROM products; END $$;",
        "",
        "   ",
        None,
    ],
)
def test_invalid_non_select_queries(query):
    with pytest.raises(ValueError, match="Apenas consultas SELECT são permitidas"):
        validate_readonly_sql(query)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM products; DROP TABLE products;",
        "SELECT 1; DELETE FROM orders;",
        "SELECT * FROM products; UPDATE products SET stock_qty = 999;",
        "SELECT 1;;",
    ],
)
def test_stacked_queries_blocked(query):
    """Garante que múltiplos comandos SQL separados por ponto e vírgula são bloqueados."""
    with pytest.raises(ValueError, match="Múltiplos comandos SQL não são permitidos"):
        validate_readonly_sql(query)
