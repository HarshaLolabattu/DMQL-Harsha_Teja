"""Create or update the read-only PostgreSQL role for the Phase 3 app.

Connects using admin/loader credentials (ADMIN_DATABASE_URL or DB_*), creates
or updates the APP_DB_USER login role with APP_DB_PASSWORD, grants CONNECT on
the target database, and applies sql/roles/setup_readonly_role.sql.
"""
import os
import re
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql

ROOT = Path(__file__).resolve().parent.parent
ROLE_SQL_FILE = ROOT / "sql" / "roles" / "setup_readonly_role.sql"
SAFE_IDENTIFIER_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def get_admin_connection():
    load_dotenv(ROOT / ".env")
    admin_url = os.getenv("ADMIN_DATABASE_URL", "").strip()
    if admin_url:
        return psycopg2.connect(admin_url)

    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "dmql_phase1"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
    )


def main():
    load_dotenv(ROOT / ".env")
    app_user = os.getenv("APP_DB_USER", "analytics_reader").strip()
    app_password = os.getenv("APP_DB_PASSWORD", "")

    if not SAFE_IDENTIFIER_RE.match(app_user):
        print(
            f"Invalid APP_DB_USER '{app_user}'. Use lowercase letters, digits, and underscores.",
            file=sys.stderr,
        )
        sys.exit(1)

    if not app_password:
        print(
            "APP_DB_PASSWORD is required in the environment or .env before creating the role.",
            file=sys.stderr,
        )
        sys.exit(1)

    role_sql = ROLE_SQL_FILE.read_text()
    if app_user != "analytics_reader":
        role_sql = role_sql.replace("analytics_reader", app_user)

    with get_admin_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            dbname = cur.fetchone()[0]

            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (app_user,))
            exists = cur.fetchone() is not None

            if exists:
                cur.execute(
                    sql.SQL(
                        "ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOINHERIT PASSWORD %s"
                    ).format(sql.Identifier(app_user)),
                    (app_password,),
                )
            else:
                cur.execute(
                    sql.SQL(
                        "CREATE ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOINHERIT PASSWORD %s"
                    ).format(sql.Identifier(app_user)),
                    (app_password,),
                )

            cur.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(dbname),
                    sql.Identifier(app_user),
                )
            )
            cur.execute(role_sql)

    action = "Updated" if exists else "Created"
    print(
        f"{action} read-only role '{app_user}' on database '{dbname}' "
        "(marts.fct_order_items, dim_date, dim_products SELECT only)."
    )


if __name__ == "__main__":
    main()
