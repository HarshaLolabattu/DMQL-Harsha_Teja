"""Unit and live PostgreSQL tests for read-only security, TLS, validation, and queries."""
from datetime import date
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import (
    DatabaseConfigError,
    DatabaseQueryError,
    build_app_connection_config,
    create_app_engine,
    format_safe_db_error,
    run_query,
)
from app.queries import (
    MARGIN_COLUMNS,
    MONTHLY_COLUMNS,
    fetch_filter_options,
    fetch_kpi_summary,
    fetch_monthly_category_revenue,
    fetch_product_margin_and_restock,
    validate_date_range,
    validate_statuses,
    validate_top_n,
)


def _clear_app_env(monkeypatch):
    for key in (
        "APP_DATABASE_URL",
        "APP_DB_HOST",
        "APP_DB_PORT",
        "APP_DB_NAME",
        "APP_DB_USER",
        "APP_DB_PASSWORD",
        "APP_DB_SSLMODE",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("app.db.load_dotenv", lambda *args, **kwargs: False)


def test_missing_app_config_does_not_fallback_to_loader_creds(monkeypatch):
    _clear_app_env(monkeypatch)
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_NAME", "dmql_phase1")
    monkeypatch.setenv("DB_USER", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "admin_secret")

    with pytest.raises(DatabaseConfigError):
        build_app_connection_config()


def test_remote_host_requires_tls(monkeypatch):
    _clear_app_env(monkeypatch)
    monkeypatch.setenv(
        "APP_DATABASE_URL",
        "postgresql://analytics_reader:secret@db.render.internal:5432/retail?sslmode=disable",
    )
    with pytest.raises(DatabaseConfigError, match="TLS is required"):
        build_app_connection_config()

    _clear_app_env(monkeypatch)
    monkeypatch.setenv("APP_DB_HOST", "db.render.internal")
    monkeypatch.setenv("APP_DB_NAME", "retail")
    monkeypatch.setenv("APP_DB_USER", "analytics_reader")
    monkeypatch.setenv("APP_DB_PASSWORD", "secret")
    monkeypatch.setenv("APP_DB_SSLMODE", "allow")
    with pytest.raises(DatabaseConfigError, match="TLS is required"):
        build_app_connection_config()


def test_default_sslmode_require_and_postgres_url_normalized(monkeypatch):
    _clear_app_env(monkeypatch)
    monkeypatch.setenv(
        "APP_DATABASE_URL",
        "postgres://analytics_reader:secret@db.render.internal:5432/retail",
    )
    url, connect_args = build_app_connection_config()
    assert url.drivername == "postgresql+psycopg2"
    assert connect_args["sslmode"] == "require"
    assert "default_transaction_read_only=on" in connect_args["options"]


def test_input_validation_rejects_invalid_filters():
    with pytest.raises(ValueError, match="Start date"):
        validate_date_range(date(2025, 12, 1), date(2025, 11, 1))

    with pytest.raises(ValueError, match="at least one"):
        validate_statuses([])

    with pytest.raises(ValueError, match="Unsupported order status"):
        validate_statuses(["shipped; DROP TABLE marts.fct_order_items"])

    for bad_n in (0, 11, -1, True):
        with pytest.raises(ValueError):
            validate_top_n(bad_n)


def test_safe_error_hides_credentials_and_sql():
    secret = "super_secret_pw_999"
    exc = RuntimeError(
        f"connection failed for postgresql://reader:{secret}@host:5432/db SELECT * FROM orders"
    )
    msg = format_safe_db_error(exc)
    assert secret not in msg
    assert "SELECT *" not in msg
    assert "postgresql://" not in msg


@pytest.fixture(scope="module")
def app_engine():
    engine = create_app_engine()
    yield engine
    engine.dispose()


def test_readonly_role_can_read_marts(app_engine):
    for table in (
        "marts.fct_order_items",
        "marts.dim_date",
        "marts.dim_products",
    ):
        df = run_query(app_engine, f"select count(*) as cnt from {table}")
        assert int(df.loc[0, "cnt"]) > 0


@pytest.mark.parametrize(
    "blocked_table",
    ["public.orders", "public.customers", "staging.stg_orders", "marts.dim_customers"],
)
def test_readonly_role_denied_on_ungranted_tables(app_engine, blocked_table):
    with pytest.raises(DatabaseQueryError, match="access denied|denied"):
        run_query(app_engine, f"select count(*) as cnt from {blocked_table}")


def test_readonly_role_blocks_writes(app_engine):
    with pytest.raises(DatabaseQueryError):
        run_query(app_engine, "delete from marts.fct_order_items where 1 = 0")


def test_monthly_revenue_filter_changes_sql_results(app_engine):
    opts = fetch_filter_options(app_engine)
    categories = opts["categories"]
    start_d = opts["min_order_date"]
    end_d = opts["max_order_date"]
    statuses = ["pending", "paid", "shipped"]

    all_df = fetch_monthly_category_revenue(app_engine, start_d, end_d, categories, statuses)
    assert not all_df.empty
    assert list(all_df.columns) == MONTHLY_COLUMNS

    # Share of each month should sum to ~100%
    month_shares = all_df.groupby("month_start_date")["share_of_month_pct"].sum()
    assert all(99.0 <= s <= 101.0 for s in month_shares)

    # Filtering to one category changes the SQL result set
    if len(categories) > 1:
        one_cat = [categories[0]]
        filtered_df = fetch_monthly_category_revenue(
            app_engine, start_d, end_d, one_cat, statuses
        )
        assert not filtered_df.empty
        assert set(filtered_df["category_name"]) == set(one_cat)
        assert len(filtered_df) < len(all_df)

    # Filtering KPI summary by status also works cleanly
    kpi_default = fetch_kpi_summary(app_engine, start_d, end_d, categories, statuses)
    kpi_all = fetch_kpi_summary(
        app_engine, start_d, end_d, categories, ["pending", "paid", "shipped", "cancelled"]
    )
    assert kpi_default["net_revenue"] > 0
    assert kpi_all["line_count"] >= kpi_default["line_count"]


def test_product_margin_and_top_n_filter(app_engine):
    opts = fetch_filter_options(app_engine)
    categories = opts["categories"]
    start_d = opts["min_order_date"]
    end_d = opts["max_order_date"]
    statuses = ["pending", "paid", "shipped"]

    top3 = fetch_product_margin_and_restock(
        app_engine, start_d, end_d, categories, statuses, top_n=3
    )
    top1 = fetch_product_margin_and_restock(
        app_engine, start_d, end_d, categories, statuses, top_n=1
    )
    assert not top3.empty
    assert list(top3.columns) == MARGIN_COLUMNS
    assert (top1["rank_in_category"] <= 1).all()
    assert len(top1) <= len(top3)
    assert (
        (top3["net_revenue"] - top3["est_cost"] - top3["est_margin"]).abs() < 0.02
    ).all()


def test_empty_results_and_bound_parameter_safety(app_engine):
    future_df = fetch_monthly_category_revenue(
        app_engine,
        date(2099, 1, 1),
        date(2099, 1, 31),
        ["Electronics"],
        ["shipped"],
    )
    assert future_df.empty
    assert list(future_df.columns) == MONTHLY_COLUMNS

    empty_cats_df = fetch_product_margin_and_restock(
        app_engine,
        date(2025, 7, 1),
        date(2025, 12, 31),
        [],
        ["shipped"],
        top_n=3,
    )
    assert empty_cats_df.empty
    assert list(empty_cats_df.columns) == MARGIN_COLUMNS

    injection_df = fetch_monthly_category_revenue(
        app_engine,
        date(2025, 7, 1),
        date(2025, 12, 31),
        ["Electronics' OR 1=1 --"],
        ["shipped"],
    )
    assert injection_df.empty
