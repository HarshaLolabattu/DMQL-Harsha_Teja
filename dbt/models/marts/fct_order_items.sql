-- Grain: one row per order line = one (order_id, product_id) pair.
-- Every join below is many-to-one onto a key that is unique at the joined side,
-- so the row count equals stg_order_items exactly (tested).
with items as (
    select * from {{ ref('stg_order_items') }}
),

orders as (
    select * from {{ ref('stg_orders') }}
),

products as (
    -- one row per product (supplier bridge already collapsed)
    select product_id, min_supply_cost from {{ ref('dim_products') }}
)

select
    i.order_item_key,
    i.order_id,
    i.product_id,
    o.customer_id,
    to_char(o.order_date, 'YYYYMMDD')::integer as order_date_key,
    to_char(o.shipped_date, 'YYYYMMDD')::integer as shipped_date_key,
    o.order_date,
    o.shipped_date,
    o.order_status,
    (o.order_status = 'cancelled') as is_cancelled,

    -- measures
    i.quantity,
    i.unit_price,
    i.discount_pct,
    round(i.quantity * i.unit_price, 2) as gross_amount,
    round(i.quantity * i.unit_price * i.discount_pct / 100.0, 2) as discount_amount,
    round(i.quantity * i.unit_price, 2)
    - round(i.quantity * i.unit_price * i.discount_pct / 100.0, 2) as net_amount,
    -- Estimated cost uses the cheapest current supplier cost (no historical cost in source).
    round(i.quantity * p.min_supply_cost, 2) as est_cost_amount,
    (o.shipped_date - o.order_date) as days_to_ship
from items as i
inner join orders as o
    on i.order_id = o.order_id
inner join products as p
    on i.product_id = p.product_id
