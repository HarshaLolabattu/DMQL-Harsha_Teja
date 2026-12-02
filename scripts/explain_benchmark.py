"""Reproducible EXPLAIN (ANALYZE, BUFFERS) comparison for Q2.

Versions (same data, same server, same session settings):
  A  baseline: no index on marts.fct_order_items           (planner's choice)
  B  partial covering index present                        (planner's choice)
  C  same index, Seq Scan disabled to force the index path (jit = off)

Writes plans to docs/plans/ and a timing summary to docs/plans/timings.md.
Uses the same DB_* variables as ingest.py (.env). Run after `dbt build`.

    python scripts/explain_benchmark.py [--runs 5]
"""
import argparse
import os
import re
import statistics
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
QUERY_FILE = ROOT / "sql" / "q2_customer_value_ranking.sql"
CREATE_INDEX = ROOT / "sql" / "explain" / "q2_create_index.sql"
DROP_INDEX = ROOT / "sql" / "explain" / "q2_drop_index.sql"
PLAN_DIR = ROOT / "docs" / "plans"

TABLES = ["marts.fct_order_items", "marts.dim_customers", "marts.dim_products", "marts.dim_date"]


def connect():
    load_dotenv(ROOT / ".env")
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "dmql_phase1"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
    )
    conn.autocommit = True  # VACUUM cannot run inside a transaction
    return conn


def load_query():
    sql = QUERY_FILE.read_text().strip()
    return sql[:-1] if sql.endswith(";") else sql


def run_sql_file(cur, path):
    cur.execute(path.read_text())


def explain(cur, query):
    cur.execute("EXPLAIN (ANALYZE, BUFFERS, SETTINGS) " + query)
    plan = "\n".join(r[0] for r in cur.fetchall())
    exec_ms = float(re.search(r"Execution Time: ([\d.]+) ms", plan).group(1))
    plan_ms = float(re.search(r"Planning Time: ([\d.]+) ms", plan).group(1))
    return plan, exec_ms, plan_ms


def fetch_result(cur, query):
    cur.execute(query)
    return cur.fetchall()


def set_session(cur, force_index=False, jit=False):
    cur.execute("RESET ALL")
    cur.execute(f"SET jit = {'on' if jit else 'off'}")
    if force_index:
        cur.execute("SET enable_seqscan = off")


def table_sizes(cur):
    cur.execute(
        """
        SELECT n.nspname || '.' || c.relname AS relation,
               c.relkind,
               c.reltuples::bigint AS est_rows,
               c.relpages AS pages,
               pg_size_pretty(pg_relation_size(c.oid)) AS size
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'marts' AND c.relkind IN ('r', 'i')
        ORDER BY c.relkind DESC, c.relname
        """
    )
    rows = cur.fetchall()
    for t in TABLES:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        rows_exact = cur.fetchone()[0]
        rows = [r if r[0] != t else r + (rows_exact,) for r in rows]
    lines = ["relation | kind | est_rows (pg_class) | pages (8 kB) | size | exact_rows"]
    lines += [" | ".join(str(x) for x in r) for r in rows]
    return "\n".join(lines)


def bench(cur, label, query, runs, force_index=False, jit=False):
    set_session(cur, force_index=force_index, jit=jit)
    times, plans = [], []
    for _ in range(runs):
        plan, exec_ms, plan_ms = explain(cur, query)
        times.append((exec_ms, plan_ms))
        plans.append(plan)
    result = fetch_result(cur, query)
    (PLAN_DIR / f"q2_{label}_first_run.txt").write_text(plans[0] + "\n")
    (PLAN_DIR / f"q2_{label}.txt").write_text(plans[-1] + "\n")
    set_session(cur)
    return times, result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--keep-index", action="store_true", help="leave the index in place afterwards")
    args = ap.parse_args()

    PLAN_DIR.mkdir(parents=True, exist_ok=True)
    query = load_query()
    conn = connect()
    cur = conn.cursor()

    cur.execute("SELECT version()")
    version = cur.fetchone()[0]

    # Baseline state: no index, fresh statistics and visibility map.
    run_sql_file(cur, DROP_INDEX)
    for t in TABLES:
        cur.execute(f"VACUUM ANALYZE {t}")

    results = {}
    timings = {}
    timings["A_no_index"], results["A"] = bench(cur, "A_no_index", query, args.runs)

    run_sql_file(cur, CREATE_INDEX)
    cur.execute("VACUUM ANALYZE marts.fct_order_items")
    sizes = table_sizes(cur)

    timings["B_index_planner_choice"], results["B"] = bench(cur, "B_index_planner_choice", query, args.runs)
    timings["C_index_forced"], results["C"] = bench(
        cur, "C_index_forced", query, args.runs, force_index=True
    )

    if not args.keep_index:
        run_sql_file(cur, DROP_INDEX)

    same = all(results[k] == results["A"] for k in results)
    (PLAN_DIR / "table_sizes.txt").write_text(sizes + "\n")

    out = [
        "# Q2 EXPLAIN (ANALYZE, BUFFERS) timings",
        "",
        f"Server: {version}",
        f"Runs per version: {args.runs}",
        f"Identical result sets across all versions: **{same}** ({len(results['A'])} rows)",
        "",
        "| Version | Execution ms (each run) | min | median | max | median planning ms |",
        "|---|---|---|---|---|---|",
    ]
    for label, t in timings.items():
        ex = [x[0] for x in t]
        pl = [x[1] for x in t]
        out.append(
            f"| {label} | {', '.join(f'{x:.3f}' for x in ex)} | {min(ex):.3f} | "
            f"{statistics.median(ex):.3f} | {max(ex):.3f} | {statistics.median(pl):.3f} |"
        )
    out += ["", "Table and index sizes (with index present):", "", "```", sizes, "```"]
    (PLAN_DIR / "timings.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))

    if not same:
        raise SystemExit("Result sets differ between versions!")


if __name__ == "__main__":
    main()
