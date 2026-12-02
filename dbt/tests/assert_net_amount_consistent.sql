-- Business rule: amounts on every line are internally consistent:
-- 0 <= net_amount <= gross_amount and gross - discount = net.
select
    order_item_key,
    gross_amount,
    discount_amount,
    net_amount
from {{ ref('fct_order_items') }}
where net_amount < 0
    or net_amount > gross_amount
    or gross_amount - discount_amount <> net_amount
