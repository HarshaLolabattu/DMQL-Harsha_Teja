-- Q2. Who are the most valuable customers, and how do they rank within their own state?
--
-- Measures (non-cancelled orders only):
--   lifetime_net_revenue = SUM(net_amount) across the customer's order lines
--   order_count          = COUNT(DISTINCT order_id)
--   avg_order_value      = lifetime_net_revenue / order_count, computed from an
--                          order-level CTE so multi-line orders are not over-weighted
--   rank_in_state        = RANK() by lifetime revenue within the customer's state
--   pct_of_total_revenue = customer revenue / all customers' revenue
-- Techniques: CTEs (order grain -> customer grain), joins, aggregation, RANK/SUM windows.
with order_totals as (
    -- Collapse line grain to ORDER grain first: one row per order.
    select
        f.order_id,
        f.customer_id,
        f.order_date,
        sum(f.net_amount) as order_net_revenue
    from marts.fct_order_items as f
    where not f.is_cancelled
    group by f.order_id, f.customer_id, f.order_date
),

customer_totals as (
    select
        customer_id,
        count(*) as order_count,
        sum(order_net_revenue) as lifetime_net_revenue,
        round(avg(order_net_revenue), 2) as avg_order_value,
        min(order_date) as first_order_date,
        max(order_date) as last_order_date
    from order_totals
    group by customer_id
),

ranked as (
    select
        c.customer_id,
        c.customer_name,
        c.customer_state,
        t.order_count,
        t.lifetime_net_revenue,
        t.avg_order_value,
        t.first_order_date,
        t.last_order_date,
        rank() over (order by t.lifetime_net_revenue desc) as overall_rank,
        rank() over (
            partition by c.customer_state
            order by t.lifetime_net_revenue desc
        ) as rank_in_state,
        round(
            100.0 * t.lifetime_net_revenue / sum(t.lifetime_net_revenue) over (),
            2
        ) as pct_of_total_revenue
    from customer_totals as t
    inner join marts.dim_customers as c
        on t.customer_id = c.customer_id
)

select
    overall_rank,
    customer_id,
    customer_name,
    customer_state,
    rank_in_state,
    order_count,
    lifetime_net_revenue,
    avg_order_value,
    pct_of_total_revenue,
    first_order_date,
    last_order_date
from ranked
where overall_rank <= 15
order by overall_rank, customer_id;
