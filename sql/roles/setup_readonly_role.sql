-- Least-privilege read-only grants for the Phase 3 application role.
-- Run scripts/setup_readonly_role.py first so the analytics_reader login role
-- exists with its password set from APP_DB_PASSWORD (never stored in SQL).

revoke all on schema public from analytics_reader;
revoke all on schema staging from analytics_reader;
revoke all on schema marts from analytics_reader;

revoke all on all tables in schema public from analytics_reader;
revoke all on all tables in schema staging from analytics_reader;
revoke all on all tables in schema marts from analytics_reader;

grant usage on schema marts to analytics_reader;
grant select on marts.fct_order_items to analytics_reader;
grant select on marts.dim_date to analytics_reader;
grant select on marts.dim_products to analytics_reader;
