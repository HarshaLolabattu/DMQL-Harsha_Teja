-- Restore the baseline (no index on the fact table).
drop index if exists marts.fct_oi_nc_customer_order_idx;
