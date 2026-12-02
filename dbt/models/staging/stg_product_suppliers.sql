select
    product_id::integer as product_id,
    supplier_id::integer as supplier_id,
    supply_cost::numeric(10, 2) as supply_cost,
    lead_time_days::integer as lead_time_days
from {{ source('retail', 'product_suppliers') }}
