select
    product_id::integer as product_id,
    trim(sku)::text as sku,
    trim(product_name)::text as product_name,
    category_id::integer as category_id,
    unit_price::numeric(10, 2) as list_price,
    discontinued::boolean as is_discontinued
from {{ source('retail', 'products') }}
