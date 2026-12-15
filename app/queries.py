"""Validated, bound-parameter analytical queries against marts.* tables."""
from datetime import date
from typing import Any, Sequence

import pandas as pd
from sqlalchemy.engine import Engine

from app.db import run_query

ALLOWED_STATUSES = ("pending", "paid", "shipped", "cancelled")
DEFAULT_STATUSES = ("pending", "paid", "shipped")

MONTHLY_COLUMNS = [
    "month_start_date",
    "category_name",
    "units",
    "orders",
    "net_revenue",
    "prev_month_net_revenue",
    "share_of_month_pct",
    "mom_change_pct",
]

MARGIN_COLUMNS = [
    "category_name",
    "rank_in_category",
    "product_id",
    "product_name",
    "units_sold",
    "net_revenue",
    "est_cost",
    "est_margin",
    "est_margin_pct",
    "preferred_supplier_name",
    "preferred_supplier_lead_time_days",
    "supplier_count",
]


def validate_date_range(start_date: date, end_date: date) -> tuple[date, date]:
    if not isinstance(start_date, date) or not isinstance(end_date, date):
        raise ValueError("Start date and end date must be valid dates.")
    if start_date > end_date:
        raise ValueError("Start date cannot be after end date.")
    return start_date, end_date


def validate_statuses(statuses: Sequence[str]) -> list[str]:
    if not statuses:
        raise ValueError("Select at least one order status.")
    cleaned: list[str] = []
    for status in statuses:
        val = str(status).strip().lower()
        if val not in ALLOWED_STATUSES:
            raise ValueError(f"Unsupported order status: {status}")
        if val not in cleaned:
            cleaned.append(val)
    return cleaned


def validate_categories(categories: Sequence[str] | None) -> list[str]:
    if categories is None:
        return []
    cleaned: list[str] = []
    for cat in categories:
        val = str(cat).strip()
        if val and val not in cleaned:
            cleaned.append(val)
    return cleaned


def validate_top_n(top_n: int) -> int:
    if isinstance(top_n, bool) or not isinstance(top_n, int):
        raise ValueError("Top N must be an integer.")
    if not 1 <= top_n <= 10:
        raise ValueError("Top N must be between 1 and 10.")
    return top_n


def fetch_filter_options(engine: Engine) -> dict[str, Any]:
    """Load available categories, statuses, and date bounds from marts.*."""
    cat_df = run_query(
        engine,
        """
        select distinct category_name
        from marts.dim_products
        order by category_name
        """,
    )
    bounds_df = run_query(
        engine,
        """
        select
            min(order_date) as min_order_date,
            max(order_date) as max_order_date
        from marts.fct_order_items
        """,
    )
    status_df = run_query(
        engine,
        """
        select distinct order_status
        from marts.fct_order_items
        order by order_status
        """,
    )

    min_date = bounds_df.loc[0, "min_order_date"] if not bounds_df.empty else None
    max_date = bounds_df.loc[0, "max_order_date"] if not bounds_df.empty else None
    statuses = [s for s in status_df["order_status"].tolist() if s in ALLOWED_STATUSES]

    return {
        "categories": cat_df["category_name"].tolist(),
        "statuses": statuses or list(ALLOWED_STATUSES),
        "min_order_date": min_date,
        "max_order_date": max_date,
    }


def fetch_kpi_summary(
    engine: Engine,
    start_date: date,
    end_date: date,
    categories: Sequence[str],
    statuses: Sequence[str],
) -> dict[str, Any]:
    """Compute top-level KPI metrics for the selected filters."""
    start_d, end_d = validate_date_range(start_date, end_date)
    clean_cats = validate_categories(categories)
    clean_statuses = validate_statuses(statuses)

    if not clean_cats:
        return {
            "net_revenue": 0.0,
            "est_margin": 0.0,
            "est_margin_pct": 0.0,
            "order_count": 0,
            "units_sold": 0,
            "line_count": 0,
        }

    sql = """
        select
            coalesce(sum(f.net_amount), 0) as net_revenue,
            coalesce(sum(f.net_amount - f.est_cost_amount), 0) as est_margin,
            round(
                100.0 * coalesce(sum(f.net_amount - f.est_cost_amount), 0)
                / nullif(sum(f.net_amount), 0),
                1
            ) as est_margin_pct,
            count(distinct f.order_id) as order_count,
            coalesce(sum(f.quantity), 0) as units_sold,
            count(*) as line_count
        from marts.fct_order_items as f
        inner join marts.dim_products as p
            on f.product_id = p.product_id
        where f.order_date between :start_date and :end_date
          and p.category_name = any(:categories)
          and f.order_status = any(:statuses)
    """
    df = run_query(
        engine,
        sql,
        {
            "start_date": start_d,
            "end_date": end_d,
            "categories": clean_cats,
            "statuses": clean_statuses,
        },
    )
    row = df.iloc[0]
    return {
        "net_revenue": float(row["net_revenue"] or 0.0),
        "est_margin": float(row["est_margin"] or 0.0),
        "est_margin_pct": float(row["est_margin_pct"] or 0.0),
        "order_count": int(row["order_count"] or 0),
        "units_sold": int(row["units_sold"] or 0),
        "line_count": int(row["line_count"] or 0),
    }


def fetch_monthly_category_revenue(
    engine: Engine,
    start_date: date,
    end_date: date,
    categories: Sequence[str],
    statuses: Sequence[str],
) -> pd.DataFrame:
    """Domain Question 1: monthly net revenue, share of month, and MoM change by category."""
    start_d, end_d = validate_date_range(start_date, end_date)
    clean_cats = validate_categories(categories)
    clean_statuses = validate_statuses(statuses)

    if not clean_cats:
        return pd.DataFrame(columns=MONTHLY_COLUMNS)

    sql = """
        with monthly as (
            select
                d.month_start_date,
                p.category_name,
                sum(f.quantity) as units,
                count(distinct f.order_id) as orders,
                sum(f.net_amount) as net_revenue
            from marts.fct_order_items as f
            inner join marts.dim_date as d
                on f.order_date_key = d.date_key
            inner join marts.dim_products as p
                on f.product_id = p.product_id
            where f.order_date between :start_date and :end_date
              and p.category_name = any(:categories)
              and f.order_status = any(:statuses)
            group by d.month_start_date, p.category_name
        ),

        with_prev as (
            select
                month_start_date,
                category_name,
                units,
                orders,
                net_revenue,
                sum(net_revenue) over (partition by month_start_date) as month_net_revenue,
                lag(net_revenue) over (
                    partition by category_name order by month_start_date
                ) as prev_month_net_revenue
            from monthly
        )

        select
            month_start_date,
            category_name,
            units,
            orders,
            net_revenue,
            prev_month_net_revenue,
            round(
                100.0 * net_revenue / nullif(month_net_revenue, 0),
                1
            ) as share_of_month_pct,
            round(
                100.0 * (net_revenue - prev_month_net_revenue)
                / nullif(prev_month_net_revenue, 0),
                1
            ) as mom_change_pct
        from with_prev
        order by month_start_date asc, net_revenue desc
    """
    df = run_query(
        engine,
        sql,
        {
            "start_date": start_d,
            "end_date": end_d,
            "categories": clean_cats,
            "statuses": clean_statuses,
        },
    )
    if df.empty:
        return pd.DataFrame(columns=MONTHLY_COLUMNS)

    for col in ("units", "orders"):
        df[col] = df[col].astype(int)
    for col in ("net_revenue", "prev_month_net_revenue", "share_of_month_pct", "mom_change_pct"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def fetch_product_margin_and_restock(
    engine: Engine,
    start_date: date,
    end_date: date,
    categories: Sequence[str],
    statuses: Sequence[str],
    top_n: int = 3,
) -> pd.DataFrame:
    """Domain Question 2: top products by estimated gross margin and supplier lead time."""
    start_d, end_d = validate_date_range(start_date, end_date)
    clean_cats = validate_categories(categories)
    clean_statuses = validate_statuses(statuses)
    limit_n = validate_top_n(top_n)

    if not clean_cats:
        return pd.DataFrame(columns=MARGIN_COLUMNS)

    sql = """
        with product_perf as (
            select
                p.category_name,
                p.product_id,
                p.product_name,
                p.preferred_supplier_name,
                p.preferred_supplier_lead_time_days,
                p.supplier_count,
                sum(f.quantity) as units_sold,
                sum(f.net_amount) as net_revenue,
                sum(f.est_cost_amount) as est_cost
            from marts.fct_order_items as f
            inner join marts.dim_products as p
                on f.product_id = p.product_id
            where f.order_date between :start_date and :end_date
              and p.category_name = any(:categories)
              and f.order_status = any(:statuses)
            group by
                p.category_name,
                p.product_id,
                p.product_name,
                p.preferred_supplier_name,
                p.preferred_supplier_lead_time_days,
                p.supplier_count
        ),

        ranked as (
            select
                category_name,
                product_id,
                product_name,
                units_sold,
                net_revenue,
                est_cost,
                preferred_supplier_name,
                preferred_supplier_lead_time_days,
                supplier_count,
                net_revenue - est_cost as est_margin,
                round(
                    100.0 * (net_revenue - est_cost) / nullif(net_revenue, 0),
                    1
                ) as est_margin_pct,
                dense_rank() over (
                    partition by category_name
                    order by net_revenue - est_cost desc
                ) as rank_in_category
            from product_perf
        )

        select
            category_name,
            rank_in_category,
            product_id,
            product_name,
            units_sold,
            net_revenue,
            est_cost,
            est_margin,
            est_margin_pct,
            preferred_supplier_name,
            preferred_supplier_lead_time_days,
            supplier_count
        from ranked
        where rank_in_category <= :top_n
        order by category_name, rank_in_category, product_id
    """
    df = run_query(
        engine,
        sql,
        {
            "start_date": start_d,
            "end_date": end_d,
            "categories": clean_cats,
            "statuses": clean_statuses,
            "top_n": limit_n,
        },
    )
    if df.empty:
        return pd.DataFrame(columns=MARGIN_COLUMNS)

    for col in (
        "rank_in_category",
        "product_id",
        "units_sold",
        "preferred_supplier_lead_time_days",
        "supplier_count",
    ):
        df[col] = df[col].astype(int)
    for col in ("net_revenue", "est_cost", "est_margin", "est_margin_pct"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df
