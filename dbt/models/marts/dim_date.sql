-- Grain: one row per calendar day, covering every order and ship date in the data
-- (padded to whole months so monthly reports have complete calendars).
with bounds as (
    select
        date_trunc('month', min(order_date))::date as start_date,
        (date_trunc('month', max(coalesce(shipped_date, order_date))) + interval '1 month - 1 day')::date as end_date
    from {{ ref('stg_orders') }}
),

days as (
    select gs::date as date_day
    from bounds,
        generate_series(bounds.start_date, bounds.end_date, interval '1 day') as gs
)

select
    to_char(date_day, 'YYYYMMDD')::integer as date_key,
    date_day,
    extract(year from date_day)::integer as year_number,
    extract(quarter from date_day)::integer as quarter_number,
    extract(month from date_day)::integer as month_number,
    to_char(date_day, 'Mon') as month_name,
    date_trunc('month', date_day)::date as month_start_date,
    extract(isodow from date_day)::integer as iso_day_of_week,
    to_char(date_day, 'Dy') as day_name,
    extract(isodow from date_day) in (6, 7) as is_weekend
from days
