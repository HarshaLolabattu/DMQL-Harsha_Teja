-- Q3. Which products earn the most estimated gross margin in each category,
--     and how fast can their preferred supplier restock them?
--
-- Measures (non-cancelled order lines):
--   net_revenue       = SUM(net_amount)
--   est_cost          = SUM(est_cost_amount)  (quantity x cheapest current supply cost)
--   est_margin        = net_revenue - est_cost
--   est_margin_pct    = est_margin / net_revenue
--   rank_in_category  = DENSE_RANK by est_margin within category; top 3 kept
-- Caveat: cost is an estimate; the source has no historical cost per order.
-- Techniques: CTE, joins to dim_products, aggregation, DENSE_RANK window.
with product_perf as (
    select
        p.category_name,
        p.product_id,
        p.product_name,
        p.preferred_supplier_name,
        p.preferred_supplier_lead_time_days,
        p.supplier_count,
        sum(f.quantity) as units_sold,
        sum(f.net_amount) as net_revenue,
        sum(f.est_cost_amount) as est_cost
    from marts.fct_order_items as f
    inner join marts.dim_products as p
        on f.product_id = p.product_id
    where not f.is_cancelled
    group by
        p.category_name,
        p.product_id,
        p.product_name,
        p.preferred_supplier_name,
        p.preferred_supplier_lead_time_days,
        p.supplier_count
),

ranked as (
    select
        category_name,
        product_id,
        product_name,
        units_sold,
        net_revenue,
        est_cost,
        preferred_supplier_name,
        preferred_supplier_lead_time_days,
        supplier_count,
        net_revenue - est_cost as est_margin,
        round(
            100.0 * (net_revenue - est_cost) / nullif(net_revenue, 0), 1
        ) as est_margin_pct,
        dense_rank() over (
            partition by category_name
            order by net_revenue - est_cost desc
        ) as rank_in_category
    from product_perf
)

select
    category_name,
    rank_in_category,
    product_id,
    product_name,
    units_sold,
    net_revenue,
    est_cost,
    est_margin,
    est_margin_pct,
    preferred_supplier_name,
    preferred_supplier_lead_time_days,
    supplier_count
from ranked
where rank_in_category <= 3
order by category_name, rank_in_category, product_id;
