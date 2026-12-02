-- Expected, nonzero fact-row count for the loaded input.
-- Full Phase 1 load: 1000 rows (dbt_project.yml). CI fixture: passed with --vars.
-- Returns a row (= failure) when the count is zero or differs from the expectation.
with actual as (
    select count(*) as actual_rows from {{ ref('fct_order_items') }}
)

select
    actual_rows,
    {{ var('expected_fct_order_items_rows') }} as expected_rows
from actual
where actual_rows = 0
    or actual_rows <> {{ var('expected_fct_order_items_rows') }}
