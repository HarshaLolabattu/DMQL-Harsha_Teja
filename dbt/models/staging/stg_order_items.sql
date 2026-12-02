select
    order_id::integer as order_id,
    product_id::integer as product_id,
    -- Single-column key for the (order_id, product_id) composite PK.
    (order_id::text || '-' || product_id::text) as order_item_key,
    quantity::integer as quantity,
    -- Price actually charged on the order (may differ from today's list price).
    unit_price::numeric(10, 2) as unit_price,
    discount_pct::numeric(5, 2) as discount_pct
from {{ source('retail', 'order_items') }}
