-- Grain: one row per customer.
select
    customer_id,
    customer_name,
    customer_email,
    customer_city,
    customer_state,
    customer_signup_date
from {{ ref('stg_customers') }}
