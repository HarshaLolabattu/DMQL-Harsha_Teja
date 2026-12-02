-- Business rule: a customer cannot place an order before their account exists.
select
    f.order_id,
    f.customer_id,
    f.order_date,
    c.customer_signup_date
from {{ ref('fct_order_items') }} as f
inner join {{ ref('dim_customers') }} as c
    on f.customer_id = c.customer_id
where f.order_date < c.customer_signup_date
