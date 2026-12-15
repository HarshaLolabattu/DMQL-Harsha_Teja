{#
    Re-apply read-only SELECT grants when dbt rebuilds the three app-facing mart tables.
    Safe no-op in fresh CI containers before the analytics_reader role exists.
#}
{% macro grant_app_readonly() -%}
    {%- set app_role = env_var('APP_DB_USER', 'analytics_reader') -%}
    {%- if this.identifier in ['fct_order_items', 'dim_date', 'dim_products'] -%}
        do $$
        begin
            if exists (select 1 from pg_roles where rolname = '{{ app_role }}') then
                execute format('grant usage on schema %I to %I', '{{ this.schema }}', '{{ app_role }}');
                execute format('grant select on %I.%I to %I', '{{ this.schema }}', '{{ this.identifier }}', '{{ app_role }}');
            end if;
        end
        $$
    {%- else -%}
        select 1
    {%- endif -%}
{%- endmacro %}
