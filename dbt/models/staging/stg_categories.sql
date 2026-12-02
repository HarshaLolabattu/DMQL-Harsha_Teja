select
    category_id::integer as category_id,
    trim(category_name)::text as category_name
from {{ source('retail', 'categories') }}
