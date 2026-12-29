CREATE TABLE products (
    id SERIAL PRIMARY KEY,
    sku VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(120) NOT NULL,
    stock_qty INT NOT NULL CHECK (stock_qty >= 0),
    min_stock INT NOT NULL CHECK (min_stock >= 0),
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price >= 0)
);

CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    customer_name VARCHAR(120) NOT NULL,
    product_id INT NOT NULL REFERENCES products(id),
    quantity INT NOT NULL CHECK (quantity > 0),
    total_amount NUMERIC(10, 2) NOT NULL CHECK (total_amount >= 0),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO products (sku, name, stock_qty, min_stock, unit_price) VALUES
('NB-001', 'Notebook Pro 14"', 4, 10, 5200.00),
('MS-002', 'Mouse Ergonômico Sem Fio', 45, 15, 189.90),
('MN-003', 'Monitor 27" 4K', 2, 5, 2150.00);

INSERT INTO orders (customer_name, product_id, quantity, total_amount) VALUES
('TechSul Ltda', 1, 2, 10400.00),
('Varejo Express', 2, 10, 1899.00),
('Studio Alpha', 3, 1, 2150.00);
