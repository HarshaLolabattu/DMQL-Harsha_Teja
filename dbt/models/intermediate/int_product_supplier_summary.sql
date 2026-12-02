-- Collapse the product <-> supplier bridge to exactly ONE row per product.
-- Joining product_suppliers directly to order lines would duplicate every line
-- for products with two suppliers (fanout) and double-count revenue.
with ranked as (
    select
        product_id,
        supplier_id,
        supply_cost,
        lead_time_days,
        row_number() over (
            partition by product_id
            order by supply_cost asc, lead_time_days asc, supplier_id asc
        ) as cost_rank
    from {{ ref('stg_product_suppliers') }}
),

summary as (
    select
        product_id,
        count(*) as supplier_count,
        min(supply_cost) as min_supply_cost,
        round(avg(supply_cost), 2) as avg_supply_cost,
        min(lead_time_days) as min_lead_time_days,
        max(lead_time_days) as max_lead_time_days
    from ranked
    group by product_id
)

select
    s.product_id,
    s.supplier_count,
    s.min_supply_cost,
    s.avg_supply_cost,
    s.min_lead_time_days,
    s.max_lead_time_days,
    r.supplier_id as preferred_supplier_id,
    r.lead_time_days as preferred_supplier_lead_time_days
from summary as s
inner join ranked as r
    on s.product_id = r.product_id
    and r.cost_rank = 1
