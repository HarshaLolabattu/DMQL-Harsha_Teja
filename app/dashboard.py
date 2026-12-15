"""Streamlit analytical dashboard backed by PostgreSQL marts.* tables."""
from datetime import date
from pathlib import Path
import sys

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import DatabaseConfigError, DatabaseQueryError, create_app_engine
from app.queries import (
    DEFAULT_STATUSES,
    fetch_filter_options,
    fetch_kpi_summary,
    fetch_monthly_category_revenue,
    fetch_product_margin_and_restock,
)

CACHE_TTL_SECONDS = 300

st.set_page_config(
    page_title="Retail Orders & Supplier Analytics",
    layout="wide",
)


@st.cache_resource
def get_engine():
    return create_app_engine()


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def load_filter_options() -> dict:
    return fetch_filter_options(get_engine())


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def load_kpi_summary(
    start_date: date,
    end_date: date,
    categories: tuple[str, ...],
    statuses: tuple[str, ...],
) -> dict:
    return fetch_kpi_summary(get_engine(), start_date, end_date, categories, statuses)


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def load_monthly_revenue(
    start_date: date,
    end_date: date,
    categories: tuple[str, ...],
    statuses: tuple[str, ...],
) -> pd.DataFrame:
    return fetch_monthly_category_revenue(
        get_engine(), start_date, end_date, categories, statuses
    )


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def load_product_margin(
    start_date: date,
    end_date: date,
    categories: tuple[str, ...],
    statuses: tuple[str, ...],
    top_n: int,
) -> pd.DataFrame:
    return fetch_product_margin_and_restock(
        get_engine(), start_date, end_date, categories, statuses, top_n=top_n
    )


def render_monthly_charts(df: pd.DataFrame) -> None:
    chart_df = df.copy()
    chart_df["month_dt"] = pd.to_datetime(chart_df["month_start_date"])
    chart_df["month_label"] = chart_df["month_dt"].dt.strftime("%b %Y")
    month_order = (
        chart_df[["month_dt", "month_label"]]
        .drop_duplicates()
        .sort_values("month_dt")["month_label"]
        .tolist()
    )

    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("**Monthly Net Revenue ($) by Category**")
        line_chart = (
            alt.Chart(chart_df)
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X(
                    "month_label:N",
                    sort=month_order,
                    title="Order Month",
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y(
                    "net_revenue:Q",
                    title="Net Revenue (USD $)",
                    axis=alt.Axis(format="$,.0f"),
                ),
                color=alt.Color("category_name:N", title="Category"),
                tooltip=[
                    alt.Tooltip("month_label:N", title="Month"),
                    alt.Tooltip("category_name:N", title="Category"),
                    alt.Tooltip("net_revenue:Q", title="Net Revenue ($)", format="$,.2f"),
                    alt.Tooltip("share_of_month_pct:Q", title="Month Share (%)", format=".1f"),
                    alt.Tooltip("mom_change_pct:Q", title="MoM Change (%)", format="+.1f"),
                    alt.Tooltip("orders:Q", title="Orders", format=",d"),
                    alt.Tooltip("units:Q", title="Units Sold", format=",d"),
                ],
            )
            .properties(height=340)
        )
        st.altair_chart(line_chart, width="stretch")

    with col_right:
        st.markdown("**Monthly Revenue Share (%) by Category**")
        share_chart = (
            alt.Chart(chart_df)
            .mark_bar()
            .encode(
                x=alt.X(
                    "month_label:N",
                    sort=month_order,
                    title="Order Month",
                    axis=alt.Axis(labelAngle=0),
                ),
                y=alt.Y(
                    "share_of_month_pct:Q",
                    title="Share of Monthly Revenue (%)",
                    scale=alt.Scale(domain=[0, 100]),
                ),
                color=alt.Color("category_name:N", title="Category"),
                tooltip=[
                    alt.Tooltip("month_label:N", title="Month"),
                    alt.Tooltip("category_name:N", title="Category"),
                    alt.Tooltip("share_of_month_pct:Q", title="Month Share (%)", format=".1f"),
                    alt.Tooltip("net_revenue:Q", title="Net Revenue ($)", format="$,.2f"),
                ],
            )
            .properties(height=340)
        )
        st.altair_chart(share_chart, width="stretch")


def render_margin_charts(df: pd.DataFrame) -> None:
    chart_df = df.copy()
    chart_df["product_label"] = (
        chart_df["product_name"] + " (" + chart_df["category_name"] + ")"
    )

    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("**Top Products by Estimated Gross Margin ($)**")
        bar_height = max(320, min(560, 26 * len(chart_df)))
        bar_chart = (
            alt.Chart(chart_df)
            .mark_bar()
            .encode(
                x=alt.X(
                    "est_margin:Q",
                    title="Estimated Gross Margin (USD $)",
                    axis=alt.Axis(format="$,.0f"),
                ),
                y=alt.Y("product_label:N", sort="-x", title="Product"),
                color=alt.Color("category_name:N", title="Category"),
                tooltip=[
                    alt.Tooltip("category_name:N", title="Category"),
                    alt.Tooltip("rank_in_category:Q", title="Category Rank"),
                    alt.Tooltip("product_name:N", title="Product"),
                    alt.Tooltip("est_margin:Q", title="Est. Margin ($)", format="$,.2f"),
                    alt.Tooltip("est_margin_pct:Q", title="Est. Margin (%)", format=".1f"),
                    alt.Tooltip("net_revenue:Q", title="Net Revenue ($)", format="$,.2f"),
                    alt.Tooltip("est_cost:Q", title="Est. Cost ($)", format="$,.2f"),
                    alt.Tooltip("units_sold:Q", title="Units Sold", format=",d"),
                    alt.Tooltip("preferred_supplier_name:N", title="Preferred Supplier"),
                    alt.Tooltip(
                        "preferred_supplier_lead_time_days:Q",
                        title="Lead Time (days)",
                        format="d",
                    ),
                ],
            )
            .properties(height=bar_height)
        )
        st.altair_chart(bar_chart, width="stretch")

    with col_right:
        st.markdown("**Estimated Margin ($) vs. Preferred Supplier Lead Time (days)**")
        scatter_chart = (
            alt.Chart(chart_df)
            .mark_circle(opacity=0.85)
            .encode(
                x=alt.X(
                    "preferred_supplier_lead_time_days:Q",
                    title="Preferred Supplier Lead Time (days)",
                    scale=alt.Scale(zero=False, padding=1),
                ),
                y=alt.Y(
                    "est_margin:Q",
                    title="Estimated Gross Margin (USD $)",
                    axis=alt.Axis(format="$,.0f"),
                ),
                size=alt.Size("units_sold:Q", title="Units Sold"),
                color=alt.Color("category_name:N", title="Category"),
                tooltip=[
                    alt.Tooltip("product_name:N", title="Product"),
                    alt.Tooltip("category_name:N", title="Category"),
                    alt.Tooltip("est_margin:Q", title="Est. Margin ($)", format="$,.2f"),
                    alt.Tooltip(
                        "preferred_supplier_lead_time_days:Q",
                        title="Lead Time (days)",
                        format="d",
                    ),
                    alt.Tooltip("preferred_supplier_name:N", title="Preferred Supplier"),
                    alt.Tooltip("units_sold:Q", title="Units Sold", format=",d"),
                ],
            )
            .properties(height=bar_height)
        )
        st.altair_chart(scatter_chart, width="stretch")


def main() -> None:
    st.title("Retail Orders & Supplier Analytics")
    st.caption(
        "Live analytical view backed by PostgreSQL (`marts.*` star schema) "
        "over a read-only connection."
    )

    try:
        options = load_filter_options()
    except DatabaseConfigError as exc:
        st.error(str(exc))
        st.stop()
    except DatabaseQueryError as exc:
        st.error(str(exc))
        st.stop()

    all_categories: list[str] = options["categories"]
    all_statuses: list[str] = options["statuses"]
    min_date: date = options["min_order_date"]
    max_date: date = options["max_order_date"]

    if not all_categories or min_date is None or max_date is None:
        st.warning("No order data is currently available in marts.fct_order_items.")
        st.stop()

    default_statuses = [s for s in DEFAULT_STATUSES if s in all_statuses] or all_statuses

    with st.sidebar:
        st.header("SQL Filters")

        exclude_partial_dec = st.checkbox(
            "Exclude partial month (Dec 2025)",
            value=False,
            help=(
                "December 2025 stops on Dec 14 in the source data. "
                "Check this box to compare full calendar months only."
            ),
        )

        effective_max_default = (
            min(max_date, date(2025, 11, 30)) if exclude_partial_dec else max_date
        )
        picked_dates = st.date_input(
            "Order date range",
            value=(min_date, effective_max_default),
            min_value=min_date,
            max_value=max_date,
        )

        selected_categories = st.multiselect(
            "Product categories",
            options=all_categories,
            default=all_categories,
        )

        selected_statuses = st.multiselect(
            "Order status",
            options=all_statuses,
            default=default_statuses,
            help="Phase 2 queries exclude cancelled orders by default.",
        )

        top_n = st.slider(
            "Top products per category",
            min_value=1,
            max_value=10,
            value=3,
        )

        st.divider()
        st.subheader("Cache behavior")
        st.caption(
            f"Query results are cached in memory for {CACHE_TTL_SECONDS} seconds "
            "(5 minutes) per unique filter combination. Changing any filter runs "
            "a parameterized PostgreSQL query when not already cached."
        )
        if st.button("Clear cache & refresh", width="stretch"):
            st.cache_data.clear()
            st.rerun()

    if not isinstance(picked_dates, (tuple, list)) or len(picked_dates) != 2:
        st.info("Select both a start date and an end date in the sidebar to load results.")
        st.stop()

    start_date, end_date = picked_dates
    if exclude_partial_dec and end_date > date(2025, 11, 30):
        end_date = date(2025, 11, 30)

    if start_date > end_date:
        st.warning("Start date cannot be after end date. Adjust the date range in the sidebar.")
        st.stop()

    if not selected_statuses:
        st.info("Select at least one order status in the sidebar to run the queries.")
        st.stop()

    if not selected_categories:
        st.info("Select at least one product category in the sidebar to display results.")
        st.stop()

    cat_key = tuple(sorted(selected_categories))
    status_key = tuple(sorted(selected_statuses))

    st.info(
        f"**Active period:** {start_date.strftime('%b %d, %Y')} to "
        f"{end_date.strftime('%b %d, %Y')}  |  "
        f"**Statuses:** {', '.join(status_key)}  |  "
        f"**Categories:** {len(cat_key)} of {len(all_categories)}"
    )
    if end_date >= date(2025, 12, 1) and max_date <= date(2025, 12, 14):
        st.caption(
            "Note: December 2025 data ends on 2025-12-14 (14 days), so December totals "
            "and month-over-month changes reflect a partial month."
        )

    try:
        kpi = load_kpi_summary(start_date, end_date, cat_key, status_key)
        monthly_df = load_monthly_revenue(start_date, end_date, cat_key, status_key)
        margin_df = load_product_margin(start_date, end_date, cat_key, status_key, top_n)
    except ValueError as exc:
        st.warning(str(exc))
        st.stop()
    except (DatabaseConfigError, DatabaseQueryError) as exc:
        st.error(str(exc))
        st.stop()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Net Revenue", f"${kpi['net_revenue']:,.2f}")
    k2.metric(
        "Estimated Gross Margin",
        f"${kpi['est_margin']:,.2f}",
        delta=f"{kpi['est_margin_pct']:.1f}% margin",
        delta_color="off",
    )
    k3.metric("Orders", f"{kpi['order_count']:,}")
    k4.metric("Units Sold", f"{kpi['units_sold']:,}")

    st.divider()

    st.subheader("1. Monthly Category Revenue and Share of Month")
    st.caption(
        "Answers: How does net revenue per product category change month over month, "
        "and what share of each month's revenue does each category contribute?"
    )

    if monthly_df.empty:
        st.info("No monthly revenue rows match the selected filters.")
    else:
        render_monthly_charts(monthly_df)
        with st.expander("View monthly category breakdown table"):
            display_monthly = monthly_df.copy()
            display_monthly["month_start_date"] = pd.to_datetime(
                display_monthly["month_start_date"]
            ).dt.strftime("%Y-%m")
            display_monthly = display_monthly.rename(
                columns={
                    "month_start_date": "Month",
                    "category_name": "Category",
                    "units": "Units Sold",
                    "orders": "Orders",
                    "net_revenue": "Net Revenue ($)",
                    "prev_month_net_revenue": "Prev Month ($)",
                    "share_of_month_pct": "Month Share (%)",
                    "mom_change_pct": "MoM Change (%)",
                }
            )
            st.dataframe(
                display_monthly,
                width="stretch",
                hide_index=True,
                column_config={
                    "Net Revenue ($)": st.column_config.NumberColumn(format="$%.2f"),
                    "Prev Month ($)": st.column_config.NumberColumn(format="$%.2f"),
                    "Month Share (%)": st.column_config.NumberColumn(format="%.1f%%"),
                    "MoM Change (%)": st.column_config.NumberColumn(format="%+.1f%%"),
                },
            )

    st.divider()

    st.subheader("2. Top Product Margin and Preferred Supplier Restock Lead Time")
    st.caption(
        "Answers: Which products earn the most estimated gross margin in each category, "
        "and how fast can their preferred supplier restock them? "
        "(Cost uses the cheapest current supplier cost from dim_products.)"
    )

    if margin_df.empty:
        st.info("No product margin rows match the selected filters.")
    else:
        render_margin_charts(margin_df)
        with st.expander(f"View top {top_n} products per category table"):
            display_margin = margin_df.rename(
                columns={
                    "category_name": "Category",
                    "rank_in_category": "Rank",
                    "product_id": "Product ID",
                    "product_name": "Product",
                    "units_sold": "Units Sold",
                    "net_revenue": "Net Revenue ($)",
                    "est_cost": "Est. Cost ($)",
                    "est_margin": "Est. Margin ($)",
                    "est_margin_pct": "Est. Margin (%)",
                    "preferred_supplier_name": "Preferred Supplier",
                    "preferred_supplier_lead_time_days": "Lead Time (days)",
                    "supplier_count": "Suppliers",
                }
            )
            st.dataframe(
                display_margin,
                width="stretch",
                hide_index=True,
                column_config={
                    "Net Revenue ($)": st.column_config.NumberColumn(format="$%.2f"),
                    "Est. Cost ($)": st.column_config.NumberColumn(format="$%.2f"),
                    "Est. Margin ($)": st.column_config.NumberColumn(format="$%.2f"),
                    "Est. Margin (%)": st.column_config.NumberColumn(format="%.1f%%"),
                },
            )

    with st.expander("PostgreSQL query & cache details"):
        st.markdown(
            f"""
            - **Schema & role:** queries run against `marts.*` only over a read-only PostgreSQL session (`default_transaction_read_only=on`).
            - **Bound parameters:** `start_date={start_date.isoformat()}`, `end_date={end_date.isoformat()}`, `categories={list(cat_key)}`, `statuses={list(status_key)}`, `top_n={top_n}`.
            - **Rows returned:** `{len(monthly_df)}` monthly rows, `{len(margin_df)}` ranked product rows, `{kpi['line_count']}` order lines aggregated.
            - **Cache:** `@st.cache_data(ttl={CACHE_TTL_SECONDS})` caches each filter tuple for 5 minutes; `@st.cache_resource` reuses the pooled SQLAlchemy engine.
            """
        )


if __name__ == "__main__":
    main()
