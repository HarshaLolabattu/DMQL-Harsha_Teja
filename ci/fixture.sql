-- Small, representative, VALID fixture for CI.
-- Loaded into a throwaway PostgreSQL container after schema.sql; never touches the live DB.
-- Shape mirrors the real data: every order status, 0% and 10% discounts, a product with
-- two suppliers (exercises the fanout guard), multi-line orders, three months of dates.
--
-- Expected fct_order_items rows = 14 (number of order_items rows below).

INSERT INTO categories (category_id, category_name) VALUES
    (1, 'Electronics'),
    (2, 'Home & Kitchen'),
    (4, 'Books');

INSERT INTO customers (customer_id, full_name, email, city, state, created_at) VALUES
    (1, 'Ava Patel', 'ava.patel1@example.com', 'Buffalo', 'NY', '2025-05-02'),
    (2, 'Liam Chen', 'liam.chen2@example.com', 'Austin', 'TX', '2025-05-20'),
    (3, 'Noah Smith', 'noah.smith3@example.com', 'Rochester', 'NY', '2025-06-11'),
    (4, 'Mia Garcia', 'mia.garcia4@example.com', 'Denver', 'CO', '2025-06-30');

INSERT INTO suppliers (supplier_id, supplier_name, contact_email, country) VALUES
    (1, 'Northwind Components', 'sales@northwind.example.com', 'USA'),
    (2, 'Pacific Goods', 'orders@pacificgoods.example.com', 'Canada'),
    (3, 'Lumen Press', 'trade@lumenpress.example.com', 'UK');

INSERT INTO products (product_id, sku, product_name, category_id, unit_price, discontinued) VALUES
    (8, 'SKU-01-0008', 'Bluetooth Speaker', 1, 59.95, FALSE),
    (9, 'SKU-01-0009', 'USB-C Hub', 1, 34.50, FALSE),
    (21, 'SKU-02-0021', 'Chef Knife', 2, 42.00, FALSE),
    (22, 'SKU-02-0022', 'French Press', 2, 27.99, TRUE),
    (31, 'SKU-04-0031', 'SQL Field Guide', 4, 18.75, FALSE);

-- Product 8 has TWO suppliers: a direct join to order lines would double those lines.
INSERT INTO product_suppliers (product_id, supplier_id, supply_cost, lead_time_days) VALUES
    (8, 1, 31.20, 7),
    (8, 2, 29.80, 12),
    (9, 1, 15.10, 5),
    (21, 2, 19.40, 9),
    (22, 2, 11.25, 14),
    (31, 3, 6.90, 21);

INSERT INTO orders (order_id, customer_id, order_date, shipped_date, status) VALUES
    (1001, 1, '2025-07-03', '2025-07-06', 'shipped'),
    (1002, 2, '2025-07-15', NULL, 'cancelled'),
    (1003, 3, '2025-08-02', '2025-08-04', 'shipped'),
    (1004, 1, '2025-08-19', NULL, 'paid'),
    (1005, 4, '2025-09-05', NULL, 'pending'),
    (1006, 2, '2025-09-21', '2025-09-26', 'shipped');

INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount_pct) VALUES
    (1001, 8, 2, 59.95, 0.00),
    (1001, 31, 1, 18.75, 0.00),
    (1001, 9, 3, 34.50, 10.00),
    (1002, 21, 1, 42.00, 0.00),
    (1002, 22, 2, 27.99, 0.00),
    (1003, 8, 1, 59.95, 10.00),
    (1003, 21, 2, 42.00, 0.00),
    (1004, 9, 1, 34.50, 0.00),
    (1004, 31, 4, 18.75, 10.00),
    (1005, 22, 1, 27.99, 0.00),
    (1005, 8, 1, 59.95, 0.00),
    (1006, 21, 1, 42.00, 10.00),
    (1006, 9, 2, 34.50, 0.00),
    (1006, 31, 2, 18.75, 0.00);
