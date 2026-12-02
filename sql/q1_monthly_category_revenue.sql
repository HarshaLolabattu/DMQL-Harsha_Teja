-- Q1. How does net revenue per product category change month over month,
--     and what share of each month's revenue does each category contribute?
--
-- Measures: net_revenue = SUM(fct.net_amount) for non-cancelled order lines;
--           units = SUM(quantity); share_of_month = category revenue / month revenue;
--           mom_change_pct = change vs the same category's previous month.
-- Techniques: star joins (fact -> dim_date, dim_products), aggregation, CTE,
--             window functions (SUM OVER, LAG OVER).
with monthly as (
    select
        d.month_start_date,
        p.category_name,
        sum(f.quantity) as units,
        count(distinct f.order_id) as orders,
        sum(f.net_amount) as net_revenue
    from marts.fct_order_items as f
    inner join marts.dim_date as d
        on f.order_date_key = d.date_key
    inner join marts.dim_products as p
        on f.product_id = p.product_id
    where not f.is_cancelled
    group by d.month_start_date, p.category_name
),

with_prev as (
    select
        month_start_date,
        category_name,
        units,
        orders,
        net_revenue,
        sum(net_revenue) over (partition by month_start_date) as month_net_revenue,
        lag(net_revenue) over (
            partition by category_name order by month_start_date
        ) as prev_month_net_revenue
    from monthly
)

select
    month_start_date,
    category_name,
    units,
    orders,
    net_revenue,
    prev_month_net_revenue,
    round(100.0 * net_revenue / month_net_revenue, 1) as share_of_month_pct,
    round(
        100.0 * (net_revenue - prev_month_net_revenue)
        / nullif(prev_month_net_revenue, 0),
        1
    ) as mom_change_pct
from with_prev
order by month_start_date asc, net_revenue desc;
