select
    order_id::integer as order_id,
    customer_id::integer as customer_id,
    order_date::date as order_date,
    shipped_date::date as shipped_date,
    lower(trim(status))::text as order_status
from {{ source('retail', 'orders') }}
