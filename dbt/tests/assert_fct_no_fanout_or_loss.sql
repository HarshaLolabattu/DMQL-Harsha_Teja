-- Fanout / double-count guard: the fact must have exactly one row per source order line,
-- and total units must reconcile with the source. Any join that multiplied or dropped
-- lines (e.g. joining the M:N supplier bridge directly) makes this return a row.
with src as (
    select count(*) as n_rows, coalesce(sum(quantity), 0) as units
    from {{ source('retail', 'order_items') }}
),

fct as (
    select count(*) as n_rows, coalesce(sum(quantity), 0) as units
    from {{ ref('fct_order_items') }}
)

select
    src.n_rows as source_rows,
    fct.n_rows as fact_rows,
    src.units as source_units,
    fct.units as fact_units
from src
cross join fct
where src.n_rows <> fct.n_rows
    or src.units <> fct.units
