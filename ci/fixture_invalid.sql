-- DELIBERATELY INVALID data, applied ON TOP of ci/fixture.sql to prove the dbt tests work.
-- Both rows still satisfy every PostgreSQL constraint in schema.sql (the rules span two
-- tables, which a CHECK constraint cannot express), so only dbt can catch them.
-- Row counts do not change, so the row-count and fanout tests should still pass.
--
-- Expected failures:
--   assert_supply_cost_below_list_price       (1 row)
--   assert_orders_not_before_customer_signup  (2 rows: both lines of order 1005)
--
-- Never run this against the live database. To restore valid data, drop and recreate the
-- CI database (scripts/run_fixture_build.sh does this) or rerun schema.sql + ci/fixture.sql.

-- 1) Supplier charges more than our list price (USB-C Hub list price is 34.50).
UPDATE product_suppliers
SET supply_cost = 39.00
WHERE product_id = 9 AND supplier_id = 1;

-- 2) Order dated before the customer's signup (customer 4 signed up 2025-06-30).
UPDATE orders
SET order_date = '2025-06-15'
WHERE order_id = 1005;
