# Q2 EXPLAIN (ANALYZE, BUFFERS) timings

Server: PostgreSQL 14.19 (Homebrew) on aarch64-apple-darwin24.4.0, compiled by Apple clang version 17.0.0 (clang-1700.0.13.3), 64-bit
Runs per version: 5
Identical result sets across all versions: **True** (15 rows)

| Version | Execution ms (each run) | min | median | max | median planning ms |
|---|---|---|---|---|---|
| A_no_index | 1.126, 0.603, 0.582, 0.601, 0.590 | 0.582 | 0.601 | 1.126 | 0.060 |
| B_index_planner_choice | 0.696, 0.625, 0.624, 0.617, 0.618 | 0.617 | 0.624 | 0.696 | 0.060 |
| C_index_forced | 0.612, 0.560, 0.557, 0.552, 0.577 | 0.552 | 0.560 | 0.612 | 0.054 |

Table and index sizes (with index present):

```
relation | kind | est_rows (pg_class) | pages (8 kB) | size | exact_rows
marts.dim_customers | r | 150 | 2 | 16 kB | 150
marts.dim_date | r | 184 | 2 | 16 kB | 184
marts.dim_products | r | 60 | 2 | 16 kB | 60
marts.fct_order_items | r | 1000 | 15 | 120 kB | 1000
marts.fct_oi_nc_customer_order_idx | i | 748 | 6 | 48 kB
```
