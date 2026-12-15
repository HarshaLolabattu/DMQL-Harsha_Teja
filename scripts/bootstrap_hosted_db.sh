#!/usr/bin/env bash
# Initialize a target PostgreSQL database (local or hosted) with Phase 1 + Phase 2 +
# Phase 3 read-only role, keeping loader/dbt credentials separate from app credentials.
#
# Required env vars (or .env):
#   DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD   (loader / dbt owner role)
#   APP_DB_USER, APP_DB_PASSWORD                      (read-only app role)
# Optional: set DB_SSLMODE=require when targeting a hosted PostgreSQL instance.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ -z "${PYTHON_BIN:-}" ]]; then
    if [[ -x "$ROOT/.venv/bin/python" ]]; then
        PYTHON_BIN="$ROOT/.venv/bin/python"
    else
        PYTHON_BIN="python3"
    fi
fi

if [[ -z "${DBT_BIN:-}" ]]; then
    if [[ -x "$ROOT/.venv/bin/dbt" ]]; then
        DBT_BIN="$ROOT/.venv/bin/dbt"
    else
        DBT_BIN="dbt"
    fi
fi

if [[ -f ".env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source ".env"
    set +a
fi

export PGHOST="${DB_HOST:-localhost}"
export PGPORT="${DB_PORT:-5432}"
export PGDATABASE="${DB_NAME:-dmql_phase1}"
export PGUSER="${DB_USER:-postgres}"
export PGPASSWORD="${DB_PASSWORD:-}"
export PGSSLMODE="${DB_SSLMODE:-prefer}"

echo ">> Applying Phase 1 schema.sql to $PGDATABASE on $PGHOST"
psql -v ON_ERROR_STOP=1 -f schema.sql

echo ">> Running Phase 1 idempotent ingestion (ingest.py)"
"$PYTHON_BIN" ingest.py

echo ">> Building Phase 2 dbt star schema and running data tests"
cd dbt
export DBT_PROFILES_DIR="$PWD"
"$DBT_BIN" build
cd ..

echo ">> Creating/updating read-only application role (${APP_DB_USER:-analytics_reader})"
"$PYTHON_BIN" scripts/setup_readonly_role.py

echo ">> Done. Run 'streamlit run app/dashboard.py' to start the dashboard."
