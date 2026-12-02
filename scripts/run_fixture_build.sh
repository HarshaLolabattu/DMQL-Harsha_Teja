#!/usr/bin/env bash
# Rebuild an ISOLATED fixture database from scratch and run dbt build against it.
# This is exactly what CI does; use it to reproduce CI locally.
#
#   scripts/run_fixture_build.sh            # valid fixture -> dbt build must pass
#   scripts/run_fixture_build.sh invalid    # valid + ci/fixture_invalid.sql -> tests must FAIL
#
# Connection: PGHOST/PGPORT/PGUSER/PGPASSWORD (defaults localhost/5432/postgres/postgres).
# The database name is always dmql_ci (override with DBT_CI_ISOLATED_DB), never the live DB.
set -euo pipefail

MODE="${1:-valid}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DBT_BIN="${DBT_BIN:-dbt}"

export PGHOST="${PGHOST:-localhost}" PGPORT="${PGPORT:-5432}"
export PGUSER="${PGUSER:-postgres}" PGPASSWORD="${PGPASSWORD:-postgres}"
export DBT_CI_ISOLATED_DB="${DBT_CI_ISOLATED_DB:-dmql_ci}"
export DBT_CI_USER="$PGUSER" DBT_CI_PASSWORD="$PGPASSWORD"
export DBT_TARGET=ci DBT_PROFILES_DIR="$ROOT/dbt"

if [[ "$DBT_CI_ISOLATED_DB" == "${DB_NAME:-dmql_phase1}" ]]; then
    echo "Refusing: fixture database must not be the live database ($DB_NAME)." >&2
    exit 2
fi

FIXTURE_ROWS=14  # number of order_items rows in ci/fixture.sql

echo ">> Recreating isolated database $DBT_CI_ISOLATED_DB"
psql -q -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $DBT_CI_ISOLATED_DB;"
psql -q -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $DBT_CI_ISOLATED_DB;"
psql -q -d "$DBT_CI_ISOLATED_DB" -v ON_ERROR_STOP=1 -f "$ROOT/schema.sql"
psql -q -d "$DBT_CI_ISOLATED_DB" -v ON_ERROR_STOP=1 -f "$ROOT/ci/fixture.sql"

if [[ "$MODE" == "invalid" ]]; then
    echo ">> Applying DELIBERATELY INVALID data (ci/fixture_invalid.sql)"
    psql -q -d "$DBT_CI_ISOLATED_DB" -v ON_ERROR_STOP=1 -f "$ROOT/ci/fixture_invalid.sql"
fi

psql -d "$DBT_CI_ISOLATED_DB" -c "SELECT COUNT(*) AS fixture_order_items FROM order_items;"

cd "$ROOT/dbt"
"$DBT_BIN" debug
VARS="{expected_fct_order_items_rows: $FIXTURE_ROWS}"
if [[ "$MODE" == "invalid" ]]; then
    # run + test (instead of build) so a failing upstream test does not SKIP the
    # downstream tests: the log then shows every test's result on the bad data.
    "$DBT_BIN" run --vars "$VARS"
    set +e
    "$DBT_BIN" test --vars "$VARS"
    STATUS=$?
    set -e
else
    set +e
    "$DBT_BIN" build --vars "$VARS"
    STATUS=$?
    set -e
fi

if [[ "$MODE" == "invalid" ]]; then
    if [[ $STATUS -eq 0 ]]; then
        echo "!! Expected dbt tests to FAIL on the invalid fixture, but tests passed." >&2
        exit 1
    fi
    echo ">> OK: dbt tests failed on the invalid fixture, as expected (exit $STATUS)."
    echo ">> Dropping throwaway database $DBT_CI_ISOLATED_DB (live database untouched)"
    psql -q -d postgres -c "DROP DATABASE IF EXISTS $DBT_CI_ISOLATED_DB;"
    exit 0
fi

exit $STATUS
