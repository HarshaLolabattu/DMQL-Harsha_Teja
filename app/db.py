"""Read-only database connection, TLS enforcement, and safe query runner."""
import logging
import os
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL, make_url
from sqlalchemy.exc import OperationalError, ProgrammingError, SQLAlchemyError

ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)

VALID_SSLMODES = {"require", "verify-ca", "verify-full", "prefer", "allow", "disable"}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class DatabaseConfigError(Exception):
    """Raised when required app database settings or TLS rules are not met."""


class DatabaseQueryError(Exception):
    """Raised when a query fails, carrying a safe user-facing message."""


def _normalize_url(raw_url: str) -> URL:
    if raw_url.startswith("postgres://"):
        raw_url = "postgresql+psycopg2://" + raw_url[len("postgres://") :]
    elif raw_url.startswith("postgresql://"):
        raw_url = "postgresql+psycopg2://" + raw_url[len("postgresql://") :]

    try:
        url = make_url(raw_url)
    except Exception as exc:
        raise DatabaseConfigError(
            "APP_DATABASE_URL is not a valid PostgreSQL connection URL."
        ) from exc

    if not url.drivername.startswith("postgresql"):
        raise DatabaseConfigError("Only PostgreSQL connections are supported.")
    if not url.username or not url.host or not url.database:
        raise DatabaseConfigError(
            "APP_DATABASE_URL must include username, host, and database name."
        )
    return url


def build_app_connection_config() -> tuple[URL, dict[str, Any]]:
    """Build SQLAlchemy URL and connect_args using only APP_DB_* / APP_DATABASE_URL.

    Never falls back to loader/dbt credentials (DB_*). Enforces TLS for non-local hosts.
    """
    load_dotenv(ROOT / ".env")

    raw_url = os.getenv("APP_DATABASE_URL", "").strip()
    if raw_url:
        url = _normalize_url(raw_url)
        query_ssl = url.query.get("sslmode")
        sslmode = (os.getenv("APP_DB_SSLMODE") or query_ssl or "require").strip().lower()
        clean_query = {k: v for k, v in url.query.items() if k != "sslmode"}
        url = url.set(query=clean_query)
    else:
        host = os.getenv("APP_DB_HOST", "").strip()
        port_raw = os.getenv("APP_DB_PORT", "5432").strip()
        dbname = os.getenv("APP_DB_NAME", "").strip()
        user = os.getenv("APP_DB_USER", "").strip()
        password = os.getenv("APP_DB_PASSWORD", "")
        sslmode = os.getenv("APP_DB_SSLMODE", "require").strip().lower()

        if not host or not dbname or not user or not password:
            raise DatabaseConfigError(
                "Missing read-only app database configuration. Set APP_DATABASE_URL "
                "or APP_DB_HOST, APP_DB_NAME, APP_DB_USER, and APP_DB_PASSWORD."
            )

        try:
            port = int(port_raw)
        except ValueError as exc:
            raise DatabaseConfigError("APP_DB_PORT must be a valid integer.") from exc

        url = URL.create(
            drivername="postgresql+psycopg2",
            username=user,
            password=password,
            host=host,
            port=port,
            database=dbname,
        )

    if sslmode not in VALID_SSLMODES:
        raise DatabaseConfigError(
            f"Unsupported APP_DB_SSLMODE '{sslmode}'. "
            "Use require, verify-ca, verify-full, or prefer (local only)."
        )

    host_lower = (url.host or "").lower()
    if host_lower not in LOCAL_HOSTS and sslmode in {"disable", "allow"}:
        raise DatabaseConfigError(
            "TLS is required for non-local database hosts (use sslmode=require or stronger)."
        )

    connect_args: dict[str, Any] = {
        "sslmode": sslmode,
        "connect_timeout": 10,
        "options": "-c default_transaction_read_only=on -c statement_timeout=10000",
    }
    return url, connect_args


def create_app_engine() -> Engine:
    """Create a pooled SQLAlchemy engine for read-only analytical queries."""
    url, connect_args = build_app_connection_config()
    return create_engine(
        url,
        connect_args=connect_args,
        pool_size=3,
        max_overflow=2,
        pool_pre_ping=True,
        pool_recycle=300,
    )


def format_safe_db_error(exc: Exception) -> str:
    """Return a clean user-facing error message without secrets or stack traces."""
    raw_msg = str(exc).lower()

    if "permission denied" in raw_msg or "insufficientprivilege" in raw_msg:
        return "Database access denied: the app role can only read analytical mart tables."
    if "read-only transaction" in raw_msg:
        return "Write operations are blocked because the app session is read-only."
    if "timeout" in raw_msg or "timed out" in raw_msg:
        return "The database request timed out. Please narrow the filters and try again."
    if "password authentication failed" in raw_msg or "authentication failed" in raw_msg:
        return "Database authentication failed. Check the read-only app credentials."
    if "ssl" in raw_msg and ("required" in raw_msg or "certificate" in raw_msg):
        return "Could not establish an encrypted TLS connection to PostgreSQL."
    if isinstance(exc, OperationalError) or "could not connect" in raw_msg:
        return (
            "Could not reach the PostgreSQL database. If the hosted service is waking up, "
            "wait a few seconds and refresh."
        )
    if isinstance(exc, ProgrammingError):
        return "The analytical query failed against the database schema."
    return "An unexpected database error occurred while loading the analytics."


def run_query(
    engine: Engine, sql: str, params: dict[str, Any] | None = None
) -> pd.DataFrame:
    """Execute a bound-parameter SELECT query and return the result as a DataFrame."""
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql), params or {})
            columns = list(result.keys())
            rows = result.fetchall()
        return pd.DataFrame(rows, columns=columns)
    except SQLAlchemyError as exc:
        logger.warning("Database query failed (%s)", type(exc).__name__)
        raise DatabaseQueryError(format_safe_db_error(exc)) from exc
