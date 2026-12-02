-- Business rule: every supplier must sell a product to us for less than our list price
-- (otherwise each sale loses money). PostgreSQL constraints cannot express this because
-- it spans two tables, so it is enforced here.
select
    ps.product_id,
    ps.supplier_id,
    ps.supply_cost,
    p.list_price
from {{ ref('stg_product_suppliers') }} as ps
inner join {{ ref('stg_products') }} as p
    on ps.product_id = p.product_id
where ps.supply_cost >= p.list_price
