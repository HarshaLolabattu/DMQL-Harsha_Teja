{#
    Re-apply read-only SELECT grants once at the end of a dbt run/build so
    concurrent model threads never contend on pg_namespace / pg_class catalog rows.
    Safe no-op in fresh CI containers before the analytics_reader role exists.
#}
{% macro grant_app_readonly() -%}
    {%- set app_role = env_var('APP_DB_USER', 'analytics_reader') -%}
    do $$
    declare
        tbl text;
    begin
        if exists (select 1 from pg_roles where rolname = '{{ app_role }}') then
            if exists (select 1 from pg_namespace where nspname = 'marts') then
                execute format('grant usage on schema marts to %I', '{{ app_role }}');
            end if;
            foreach tbl in array array['fct_order_items', 'dim_date', 'dim_products'] loop
                if to_regclass('marts.' || tbl) is not null then
                    execute format('grant select on marts.%I to %I', tbl, '{{ app_role }}');
                end if;
            end loop;
        end if;
    end
    $$
{%- endmacro %}
