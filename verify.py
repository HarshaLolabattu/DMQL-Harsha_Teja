from sqlalchemy import text
from ingest import get_engine


def run_query(conn, title, sql):
    print(f"\n=== {title} ===")
    result = conn.execute(text(sql))
    cols = list(result.keys())
    rows = result.fetchall()
    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows)) for i, c in enumerate(cols)]
    header = " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(cols))
    print(header)
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(" | ".join(str(r[i]).ljust(widths[i]) for i in range(len(cols))))


def main():
    engine = get_engine()
    with engine.connect() as conn:
        run_query(
            conn,
            "1. Table Row Counts",
            """
            SELECT 'categories' AS table_name, COUNT(*) AS row_count FROM categories
            UNION ALL SELECT 'customers', COUNT(*) FROM customers
            UNION ALL SELECT 'suppliers', COUNT(*) FROM suppliers
            UNION ALL SELECT 'products', COUNT(*) FROM products
            UNION ALL SELECT 'product_suppliers', COUNT(*) FROM product_suppliers
            UNION ALL SELECT 'orders', COUNT(*) FROM orders
            UNION ALL SELECT 'order_items', COUNT(*) FROM order_items;
            """,
        )

        run_query(
            conn,
            "2. Duplicate-Key Checks (Expected: 0)",
            """
            SELECT 'dup_categories_pk' AS check_name, COUNT(*) - COUNT(DISTINCT category_id) AS violations FROM categories
            UNION ALL SELECT 'dup_customers_email', COUNT(*) - COUNT(DISTINCT email) FROM customers
            UNION ALL SELECT 'dup_products_sku', COUNT(*) - COUNT(DISTINCT sku) FROM products
            UNION ALL SELECT 'dup_order_items_pk', COUNT(*) - COUNT(DISTINCT (order_id, product_id)) FROM order_items
            UNION ALL SELECT 'dup_product_suppliers_pk', COUNT(*) - COUNT(DISTINCT (product_id, supplier_id)) FROM product_suppliers;
            """,
        )

        run_query(
            conn,
            "3. Referential Integrity Checks (Expected: 0)",
            """
            SELECT 'orphan_products_category' AS check_name, COUNT(*) AS violations
            FROM products p LEFT JOIN categories c ON p.category_id = c.category_id WHERE c.category_id IS NULL
            UNION ALL SELECT 'orphan_orders_customer', COUNT(*)
            FROM orders o LEFT JOIN customers c ON o.customer_id = c.customer_id WHERE c.customer_id IS NULL
            UNION ALL SELECT 'orphan_order_items_order', COUNT(*)
            FROM order_items oi LEFT JOIN orders o ON oi.order_id = o.order_id WHERE o.order_id IS NULL
            UNION ALL SELECT 'orphan_order_items_product', COUNT(*)
            FROM order_items oi LEFT JOIN products p ON oi.product_id = p.product_id WHERE p.product_id IS NULL
            UNION ALL SELECT 'orphan_ps_product', COUNT(*)
            FROM product_suppliers ps LEFT JOIN products p ON ps.product_id = p.product_id WHERE p.product_id IS NULL
            UNION ALL SELECT 'orphan_ps_supplier', COUNT(*)
            FROM product_suppliers ps LEFT JOIN suppliers s ON ps.supplier_id = s.supplier_id WHERE s.supplier_id IS NULL;
            """,
        )

        run_query(
            conn,
            "4. Domain-Quality Checks (Expected: 0)",
            """
            SELECT 'invalid_price_or_qty' AS check_name, COUNT(*) AS violations
            FROM order_items WHERE quantity <= 0 OR unit_price <= 0 OR discount_pct < 0 OR discount_pct > 100
            UNION ALL SELECT 'invalid_ship_dates', COUNT(*)
            FROM orders WHERE (status = 'shipped' AND (shipped_date IS NULL OR shipped_date < order_date))
                           OR (status <> 'shipped' AND shipped_date IS NOT NULL)
            UNION ALL SELECT 'supply_cost_vs_retail_price', COUNT(*)
            FROM product_suppliers ps JOIN products p ON ps.product_id = p.product_id
            WHERE ps.supply_cost <= 0 OR ps.supply_cost >= p.unit_price OR ps.lead_time_days < 1;
            """,
        )

        run_query(
            conn,
            "5. Order Item Key & Measure Summary",
            """
            SELECT
                COUNT(*) AS order_item_rows,
                MIN(order_id) AS min_order_id,
                MAX(order_id) AS max_order_id,
                SUM(quantity) AS total_units_sold,
                ROUND(SUM(quantity * unit_price), 2) AS gross_revenue,
                ROUND(SUM(quantity * unit_price * (1 - discount_pct / 100.0)), 2) AS net_revenue
            FROM order_items;
            """,
        )

        run_query(
            conn,
            "6. Supplier Link Key & Measure Summary",
            """
            SELECT
                COUNT(*) AS supplier_link_rows,
                ROUND(SUM(supply_cost), 2) AS total_supply_cost,
                SUM(lead_time_days) AS total_lead_time_days
            FROM product_suppliers;
            """,
        )


if __name__ == "__main__":
    main()
