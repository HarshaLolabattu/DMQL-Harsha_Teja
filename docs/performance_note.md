# Performance Note: Q2 with `EXPLAIN (ANALYZE, BUFFERS)`

**Query investigated:** [`sql/q2_customer_value_ranking.sql`](../sql/q2_customer_value_ranking.sql), the customer leaderboard. It filters non-cancelled lines, aggregates to order grain, then to customer grain, joins `dim_customers`, and ranks with three window functions. I picked it because an application would run it repeatedly, and because it reads only four fact columns, which makes a covering index a real candidate.

**Environment:** PostgreSQL 14.19 (Homebrew) on macOS (Apple Silicon), default settings (`shared_buffers` 128 MB, `random_page_cost` 4, `seq_page_cost` 1). Data: the full Phase 1 load after `dbt build`. I ran `VACUUM ANALYZE` on all four mart tables after loading and again after creating the index, so statistics and the visibility map are current.

**Reproduce:** `python scripts/explain_benchmark.py --runs 5` (after `dbt build`). It writes every plan to [`docs/plans/`](plans/) and the timings to [`docs/plans/timings.md`](plans/timings.md), checks that all versions return identical rows, and drops the index at the end.

## 1. Table sizes

| Relation | Rows | 8 kB pages | Size |
|---|---:|---:|---:|
| `marts.fct_order_items` | 1,000 (748 non-cancelled) | 15 | 120 kB |
| `marts.dim_customers` | 150 | 2 | 16 kB |
| `marts.dim_products` | 60 | 2 | 16 kB |
| `marts.dim_date` | 184 | 2 | 16 kB |
| index `fct_oi_nc_customer_order_idx` (partial) | 748 | 6 | 48 kB |

The whole star schema fits in 21 pages (27 pages with the index). Every warm steady-state plan below reports `shared hit` only, meaning all pages were already in PostgreSQL's buffer cache, except the cold run in Section 4 (and the first run of version C, which read 5 pages of the newly created index).

## 2. Baseline plan (version A, no index)

[Plan A](plans/q2_A_no_index.txt), read bottom-up:

- **Scan:** `Seq Scan on fct_order_items` with `Filter: (NOT is_cancelled)`. It reads all 15 pages and removes 252 rows. Estimated 748 rows, actual 748. The estimate is exact because `ANALYZE` stores the boolean's value frequencies.
- **Aggregation:** two stacked `HashAggregate` nodes, one for each CTE.
  - Order grain: estimated 468 groups, actual 416.
  - Customer grain: estimated **200**, actual **125**. PostgreSQL has no statistics for a column coming out of an already-grouped subquery, so it falls back to its default of 200 distinct values. This is the biggest misestimate in the plan.
- **Join:** `Hash Join` with `dim_customers` (Seq Scan, 2 pages, 150 rows). The aggregated side is hashed. Estimated 150 rows, actual 125.
- **Windows and filter:** three `WindowAgg` nodes, one each for `rank_in_state`, `overall_rank`, and the total-revenue `sum() over ()`. They need two window sorts (by state then revenue, and by revenue), plus one final sort for `ORDER BY`. All are in-memory quicksorts of 27-42 kB.
  - `Subquery Scan on ranked` then applies `Filter: (ranked.overall_rank <= 15)`, keeping 15 of 125 rows (removing 110). The planner estimated 50 rows here (its default 1/3 selectivity on an inequality over a window output with 150 estimated rows).
- **Cost check:** the Seq Scan cost of 25.00 is exactly 15 pages * 1.0 + 1,000 rows * 0.01 (CPU per tuple) + 1,000 * 0.0025 (filter operator).

The misestimates (200 vs 125, 468 vs 416, 50 vs 15) do not change the plan shape. Every hash table fits in memory with `Batches: 1`, so they are harmless at this size.

## 3. The justified index and the comparison

```sql
create index fct_oi_nc_customer_order_idx
on marts.fct_order_items (customer_id, order_id, order_date)
include (net_amount) where not is_cancelled;
```

Why this index:
- **Partial:** Q2 never reads cancelled lines, so the index excludes them.
- **Covering:** it holds every column Q2 reads from the fact table, so an Index Only Scan never touches the heap.
- **Ordered:** it is keyed on the `GROUP BY` columns starting with `customer_id`, matching both the order-level and customer-level grouping keys.

Rewriting the query would not help instead, because Q2 already pre-aggregates to order grain once.

| Version | What changed | Fact access path | Fact pages read | Median exec ms (5 runs) | Range ms | Plan |
|---|---|---|---:|---:|---:|---|
| **A** | no index | Seq Scan + filter | 15 | **0.601** | 0.582 - 1.126 | [Plan A](plans/q2_A_no_index.txt) |
| **B** | index exists, planner chooses | Seq Scan + filter (index ignored) | 15 | **0.624** | 0.617 - 0.696 | [Plan B](plans/q2_B_index_planner_choice.txt) |
| **C** | index forced (`enable_seqscan=off`, `jit=off`) | Index Only Scan, `Heap Fetches: 0` | 6 | **0.560** | 0.552 - 0.612 | [Plan C](plans/q2_C_index_forced.txt) |

All versions return the same 15 rows (checked in the script by comparing full result lists).

**Interpretation:**

- **B: the planner correctly rejects the index.** The Index Only Scan is estimated at 35.49, against 25.00 for the Seq Scan. Its pages are costed as random reads (`random_page_cost` = 4) and it must still return 75% of the table. When most rows qualify and the table is only 15 pages, a sequential scan is the right plan.
- **C: forcing the index reads 60% fewer pages (6 vs 15)** and avoids the heap entirely, thanks to the visibility map set by `VACUUM`. On the first run of version C ([first run](plans/q2_C_index_forced_first_run.txt)), 5 index pages were `read` into `shared_buffers`; subsequent runs hit all 6 in memory. Still, the median improves by only 0.041 ms (about 7%), which is much smaller than A's own run-to-run spread (0.544 ms). All pages are cached, so reading 9 fewer in-memory pages saves almost nothing while the aggregations, join, and window sorts dominate. There is no real speedup, so I have **not** added this index to the dbt model.
- **Note on `enable_seqscan = off` and JIT:** disabling sequential scans adds a `10^10` cost penalty to unavoidable sequential scans (such as `dim_customers`). On PostgreSQL builds with LLVM JIT enabled (not included in Homebrew's PostgreSQL 14 build, but present in many Linux packages), that inflated cost crosses `jit_above_cost` (100,000) and triggers unnecessary JIT compilation. Setting `jit = off` in the benchmark script keeps version C comparable across platforms.

## 4. Caching and small-data limitations

- **Cold vs warm.** Right after restarting PostgreSQL (`pg_ctl -D /opt/homebrew/var/postgresql@14 restart`, emptying `shared_buffers`):
  - [First run](plans/q2_A_cold_after_restart.txt): `shared hit=12 read=17` during execution (all 15 pages of `fct_order_items` plus 2 pages of `dim_customers`), plus `shared hit=122 read=32` catalog pages during planning. Planning took 7.47 ms and execution 7.20 ms.
  - [Second run](plans/q2_A_warm_second_run.txt), same session: `shared hit=17`, 0.09 ms planning and 0.60 ms execution.
  - Buffer and catalog caching cut execution time by roughly 12x, a much bigger effect than any index here. "read" means the page was not in PostgreSQL's own `shared_buffers`; it was likely still in the OS page cache, so even the cold run is not a true disk read.
- **Measurement overhead.** `EXPLAIN ANALYZE` times every node. On sub-millisecond queries that instrumentation is a noticeable share of the total, so absolute numbers are inflated and only differences within the same setup are comparable. The first run of each version is usually the slowest (A: 1.126 ms vs 0.601 ms median) because of session and cache warm-up.
- **Scale.** At 1,000 rows the differences between A, B, and C are within noise, and timings will vary by machine. The plan *choice* would change with scale. With millions of fact rows, a partial covering index (4 narrow columns against 18 in the heap) would cut I/O dramatically, especially when data is not cached or for a selective filter (such as one customer's history). On this dataset, the sequential scan is the right plan.
