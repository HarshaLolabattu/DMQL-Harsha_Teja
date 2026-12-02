-- Grain: one row per product. Category is denormalized in (star, not snowflake),
-- and supplier facts are pre-aggregated to product grain.
select
    p.product_id,
    p.sku,
    p.product_name,
    p.category_id,
    c.category_name,
    p.list_price,
    p.is_discontinued,
    coalesce(s.supplier_count, 0) as supplier_count,
    s.preferred_supplier_id,
    sup.supplier_name as preferred_supplier_name,
    sup.supplier_country as preferred_supplier_country,
    s.preferred_supplier_lead_time_days,
    s.min_supply_cost,
    s.avg_supply_cost,
    s.min_lead_time_days,
    s.max_lead_time_days
from {{ ref('stg_products') }} as p
inner join {{ ref('stg_categories') }} as c
    on p.category_id = c.category_id
left join {{ ref('int_product_supplier_summary') }} as s
    on p.product_id = s.product_id
left join {{ ref('stg_suppliers') }} as sup
    on s.preferred_supplier_id = sup.supplier_id
