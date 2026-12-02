select
    customer_id::integer as customer_id,
    trim(full_name)::text as customer_name,
    lower(trim(email))::text as customer_email,
    trim(city)::text as customer_city,
    upper(trim(state))::char(2) as customer_state,
    created_at::date as customer_signup_date
from {{ source('retail', 'customers') }}
