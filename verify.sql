-- Verification Queries for Phase 1

-- 1. Row counts across all 7 tables
SELECT 'categories' AS table_name, COUNT(*) AS row_count FROM categories
UNION ALL
SELECT 'customers', COUNT(*) FROM customers
UNION ALL
SELECT 'suppliers', COUNT(*) FROM suppliers
UNION ALL
SELECT 'products', COUNT(*) FROM products
UNION ALL
SELECT 'product_suppliers', COUNT(*) FROM product_suppliers
UNION ALL
SELECT 'orders', COUNT(*) FROM orders
UNION ALL
SELECT 'order_items', COUNT(*) FROM order_items;

-- 2. Duplicate-key checks (primary and candidate keys; all must return 0)
SELECT 'dup_categories_pk' AS check_name, COUNT(*) - COUNT(DISTINCT category_id) AS violations FROM categories
UNION ALL
SELECT 'dup_customers_email', COUNT(*) - COUNT(DISTINCT email) FROM customers
UNION ALL
SELECT 'dup_products_sku', COUNT(*) - COUNT(DISTINCT sku) FROM products
UNION ALL
SELECT 'dup_order_items_pk', COUNT(*) - COUNT(DISTINCT (order_id, product_id)) FROM order_items
UNION ALL
SELECT 'dup_product_suppliers_pk', COUNT(*) - COUNT(DISTINCT (product_id, supplier_id)) FROM product_suppliers;

-- 3. Referential integrity checks (orphan foreign keys; all must return 0)
SELECT 'orphan_products_category' AS check_name, COUNT(*) AS violations
FROM products p LEFT JOIN categories c ON p.category_id = c.category_id WHERE c.category_id IS NULL
UNION ALL
SELECT 'orphan_orders_customer', COUNT(*)
FROM orders o LEFT JOIN customers c ON o.customer_id = c.customer_id WHERE c.customer_id IS NULL
UNION ALL
SELECT 'orphan_order_items_order', COUNT(*)
FROM order_items oi LEFT JOIN orders o ON oi.order_id = o.order_id WHERE o.order_id IS NULL
UNION ALL
SELECT 'orphan_order_items_product', COUNT(*)
FROM order_items oi LEFT JOIN products p ON oi.product_id = p.product_id WHERE p.product_id IS NULL
UNION ALL
SELECT 'orphan_ps_product', COUNT(*)
FROM product_suppliers ps LEFT JOIN products p ON ps.product_id = p.product_id WHERE p.product_id IS NULL
UNION ALL
SELECT 'orphan_ps_supplier', COUNT(*)
FROM product_suppliers ps LEFT JOIN suppliers s ON ps.supplier_id = s.supplier_id WHERE s.supplier_id IS NULL;

-- 4. Domain-quality checks (all must return 0 violations)
SELECT 'invalid_price_or_qty' AS check_name, COUNT(*) AS violations
FROM order_items WHERE quantity <= 0 OR unit_price <= 0 OR discount_pct < 0 OR discount_pct > 100
UNION ALL
SELECT 'invalid_ship_dates', COUNT(*)
FROM orders WHERE (status = 'shipped' AND (shipped_date IS NULL OR shipped_date < order_date))
               OR (status <> 'shipped' AND shipped_date IS NOT NULL)
UNION ALL
SELECT 'supply_cost_above_retail_price', COUNT(*)
FROM product_suppliers ps JOIN products p ON ps.product_id = p.product_id
WHERE ps.supply_cost <= 0 OR ps.supply_cost >= p.unit_price OR ps.lead_time_days < 1;

-- 5. Key and measure aggregates (to verify idempotency across reruns)
SELECT
    COUNT(*) AS order_item_rows,
    MIN(order_id) AS min_order_id,
    MAX(order_id) AS max_order_id,
    SUM(quantity) AS total_units_sold,
    ROUND(SUM(quantity * unit_price), 2) AS gross_revenue,
    ROUND(SUM(quantity * unit_price * (1 - discount_pct / 100.0)), 2) AS net_revenue
FROM order_items;

SELECT
    COUNT(*) AS supplier_link_rows,
    ROUND(SUM(supply_cost), 2) AS total_supply_cost,
    SUM(lead_time_days) AS total_lead_time_days
FROM product_suppliers;
