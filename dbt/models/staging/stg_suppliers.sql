select
    supplier_id::integer as supplier_id,
    trim(supplier_name)::text as supplier_name,
    lower(trim(contact_email))::text as supplier_email,
    trim(country)::text as supplier_country
from {{ source('retail', 'suppliers') }}
