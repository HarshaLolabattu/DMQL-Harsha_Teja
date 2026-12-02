-- Candidate index for Q2 (customer value ranking).
-- Justification: Q2 reads only NON-cancelled lines and only customer_id, order_id,
-- order_date and net_amount, grouping by (order_id, customer_id, order_date).
-- A PARTIAL (where not is_cancelled) COVERING (include net_amount) index lets
-- PostgreSQL answer the fact-table part of Q2 with an Index Only Scan, without
-- reading the heap, and hands rows over already ordered by customer and order.
create index if not exists fct_oi_nc_customer_order_idx
on marts.fct_order_items (customer_id, order_id, order_date)
include (net_amount)
where not is_cancelled;
