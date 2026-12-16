# DMQL Project: Retail Orders and Supplier Analytics

An end-to-end retail order and supplier analytics project built on PostgreSQL. It cleans and loads raw CSV exports into a normalized 3NF schema (Phase 1), transforms and tests them into a dbt star schema (Phase 2), and serves interactive analytical results through a read-only Streamlit dashboard ready for Render Free deployment (Phase 3).

| Phase | What it delivers | Jump to |
|---|---|---|
| Phase 3 | Read-only PostgreSQL role, Streamlit dashboard, Render deployment, tests | [Phase 3](#phase-3-application-and-delivery) |
| Phase 2 | dbt star schema, data tests, CI, analytical SQL, EXPLAIN study | [Phase 2](#phase-2-analytical-sql-and-automated-quality) |
| Phase 1 | 3NF schema, cleaning and idempotent ingestion | [Phase 1](#dmql-phase-1-relational-modeling-and-ingestion) |

---

# Phase 3: Application and Delivery

## Goal and submission summary

**Goal:** Deliver one small, reproducible web application backed directly by our PostgreSQL analytical mart (`marts.*`), answering two core retail domain questions with interactive SQL filters, least-privilege database security, TLS, and hosted deployment support.

| Item | Location / Value |
|---|---|
| Repository | https://github.com/HarshaLolabattu/DMQL-Harsha_Teja |
| Hosted application URL | `[https://retail-analytics-dashboard-fjsf.onrender.com]` |
| Architecture diagram | [`architecture.svg`](architecture.svg) (and Mermaid below) |
| Operational schema (3NF) | [`schema.sql`](schema.sql) and [`erd.svg`](erd.svg) |
| Analytical schema (Star) | [`dbt/models/marts/`](dbt/models/marts/) and [`star_schema.svg`](star_schema.svg) |
| Dashboard code | [`app/dashboard.py`](app/dashboard.py), [`app/queries.py`](app/queries.py), [`app/db.py`](app/db.py) |
| Read-only DB role setup | [`sql/roles/setup_readonly_role.sql`](sql/roles/setup_readonly_role.sql), [`scripts/setup_readonly_role.py`](scripts/setup_readonly_role.py) |
| Security & query tests | [`tests/test_app_db.py`](tests/test_app_db.py) |
| Render deployment config | [`render.yaml`](render.yaml), [`requirements-app.txt`](requirements-app.txt) |
| Live screenshots | [`docs/screenshots/dashboard_overview.png`](docs/screenshots/dashboard_overview.png), [`docs/screenshots/dashboard_filtered.png`](docs/screenshots/dashboard_filtered.png) |
| CI workflow | https://github.com/HarshaLolabattu/DMQL-Harsha_Teja/actions/workflows/ci.yml |
| Team walkthrough video (6-8 min) | `(https://drive.google.com/file/d/1Lq11s6spj6ybQrZlGfZQJPpuVvuBocmF/view?usp=sharing)` |
| Contributions & integration notes | [`docs/contributions.md`](docs/contributions.md) |
| Final tag | `v1.0-final` (see [Final freeze checklist](#final-freeze-checklist)) |

## Data sources and terms

- **Input files:** [`data/orders_export.csv`](data/orders_export.csv) (1,007 raw rows; 1,000 valid order lines across 500 orders and 150 customers) and [`data/supplier_catalog.csv`](data/supplier_catalog.csv) (124 raw rows; 120 valid product-supplier links across 60 products and 12 suppliers).
- **Period covered:** July 1, 2025 through December 14, 2025 (December 2025 is a partial 14-day month).
- **Terms of use:** Synthetic retail dataset created for coursework; no personally identifiable real customer or supplier records are included.

## Architecture

![Architecture](architecture.svg)

```mermaid
flowchart LR
    CSV["Raw CSVs (data/)"] -->|"ingest.py (DB_*)"| PUB["PostgreSQL public (3NF)"]
    PUB -->|"dbt build (DB_*)"| STG["PostgreSQL staging (Views)"]
    STG -->|"dbt marts"| MARTS["PostgreSQL marts (Star Schema)"]
    MARTS -->|"TLS + analytics_reader (SELECT only)"| APP["Streamlit App (app/dashboard.py)"]
    APP -->|"0.0.0.0:$PORT"| WEB["Render Free / Local Browser"]
```

### Security, connections, and caching

- **Separate credentials:** Phase 1 ingestion (`ingest.py`) and Phase 2 modeling (`dbt`) use owner/loader environment variables (`DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`). The Phase 3 web app reads only `APP_DATABASE_URL` or `APP_DB_*` and never falls back to `DB_*`.
- **Read-only database role:** [`scripts/setup_readonly_role.py`](scripts/setup_readonly_role.py) creates `analytics_reader` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`) and runs [`sql/roles/setup_readonly_role.sql`](sql/roles/setup_readonly_role.sql). It grants `USAGE` on `marts` and `SELECT` only on the three tables the app queries (`marts.fct_order_items`, `marts.dim_date`, `marts.dim_products`), while denying access to `marts.dim_customers`, `public.*`, and `staging.*`. Connections also set `default_transaction_read_only=on` and a `10000 ms` `statement_timeout`.
- **TLS enforcement:** Remote connections default to `APP_DB_SSLMODE=require` and reject `disable` or `allow`. Local development on `localhost` may use `APP_DB_SSLMODE=prefer`.
- **Bound parameters & safe errors:** All SQL in [`app/queries.py`](app/queries.py) uses validated inputs and SQLAlchemy bound parameters (`:start_date`, `:end_date`, `any(:categories)`, `any(:statuses)`, `:top_n`). [`app/db.py`](app/db.py) uses a small connection pool (`pool_size=3`, `max_overflow=2`, `pool_pre_ping=True`, `pool_recycle=300`) and translates database exceptions into plain messages without leaking passwords, URLs, SQL text, or stack traces (`.streamlit/config.toml` sets `showErrorDetails = false`).
- **Cache behavior:** `get_engine()` uses `@st.cache_resource` to reuse the SQLAlchemy engine across reruns. All four query helpers (`load_filter_options`, `load_kpi_summary`, `load_monthly_revenue`, `load_product_margin`) use `@st.cache_data(ttl=300)` keyed by the active filter values (`start_date`, `end_date`, `categories`, `statuses`, `top_n`). Changing any sidebar filter executes a fresh parameterized query against PostgreSQL when that filter combination is not yet cached, and clicking **Clear cache & refresh** clears `@st.cache_data` immediately.

## Both schemas at a glance

- **Phase 1 operational schema (`public.*`, [`erd.svg`](erd.svg)):** Seven 3NF tables (`categories`, `customers`, `suppliers`, `products`, `product_suppliers`, `orders`, `order_items`) enforcing keys, check constraints, and referential integrity.
- **Phase 2 analytical schema (`marts.*`, [`star_schema.svg`](star_schema.svg)):** Star schema with one line-grain fact table (`fct_order_items`, 1,000 rows) and three dimensions (`dim_customers` 150 rows, `dim_products` 60 rows with supplier summary pre-aggregated 1:1, and `dim_date` 184 calendar days). All dashboard queries run only against `marts.*`.

## Dashboard features and screenshots

The Streamlit app ([`app/dashboard.py`](app/dashboard.py)) answers two domain questions with four Altair visualizations and live sidebar SQL filters (`Order date range`, `Exclude partial month (Dec 2025)` toggle, `Product categories`, `Order status`, and `Top products per category` slider):

1. **Monthly Category Revenue and Share of Month:** Line chart of monthly net revenue (`$`) by category and stacked bar chart of monthly revenue share (`%`), with month-over-month change tooltips and expandable data table.
2. **Top Product Margin and Preferred Supplier Restock Lead Time:** Horizontal bar chart of top-ranked products per category by estimated gross margin (`$`) and scatter plot of estimated margin (`$`) vs. preferred supplier lead time (`days`), sized by units sold.

### Default full-period view (Jul 1 - Dec 14, 2025, 6 of 6 categories, non-cancelled)

![Dashboard overview](docs/screenshots/dashboard_overview.png)

### Filtered view (partial Dec 2025 excluded, 3 of 6 categories)

![Dashboard filtered](docs/screenshots/dashboard_filtered.png)

## Key analytical findings

Using the default non-cancelled filter (`pending`, `paid`, `shipped`, Jul 1 - Dec 14, 2025):

- **Overall scale:** 416 non-cancelled orders and 1,880 units sold generated **$87,896.65** in net revenue and **$38,820.82** in estimated gross margin (**44.2%**).
- **Question 1 - Monthly revenue & category share:** Electronics leads every month, peaking in August at **39.0%** monthly share ($6,427.94, +60.3% over July) and reaching its highest monthly revenue in September ($6,461.24, 34.0% share). In October, Electronics fell 50.9% while Health & Personal Care rose 64.2% to $2,663.71 (second place). Excluding the partial December window (Jul-Nov across Electronics, Office Supplies, and Outdoor & Sports) yields **$48,932.23** net revenue across 250 orders and 869 units.
- **Question 2 - Product margin & supplier restock lead time:** **27-inch Monitor** ($3,337.50 estimated margin, 7-day lead time from Apex Tech Distributors) and **Ergonomic Desk Chair** ($3,223.80, 4-day lead time from Metro Office Wholesale) earn the highest estimated gross margin. High-margin items like **Air Fryer 4Qt** ($907.20) and **Monitor Arm** ($702.00) carry longer 12-day preferred-supplier lead times, flagging higher restock lead-time exposure.

## Limitations

- **Synthetic dataset:** Orders and supplier costs are synthetic coursework data; results illustrate modeling and query patterns rather than real retail behavior.
- **Partial final month:** December 2025 ends on December 14 (14 days), so raw December totals look artificially low unless the **Exclude partial month (Dec 2025)** filter is checked.
- **Estimated cost only:** The source catalog has no historical per-order wholesale cost, so `est_cost_amount` multiplies line quantity by the cheapest current supplier cost in `dim_products`.
- **Small data volume & free-tier hosting:** At 1,000 fact rows, PostgreSQL sequential scans finish in under a millisecond; Render Free web services spin down after 15 minutes of inactivity, adding a 30-60 second cold start on the first visit.

## Dependencies

- **Python:** 3.12 / 3.13 / 3.14
- **PostgreSQL:** 14 (local) and 16 (CI / hosted)
- **Full toolchain ([`requirements.txt`](requirements.txt)):** `pandas>=2.0.0`, `sqlalchemy>=2.0.0`, `psycopg2-binary>=2.9.0`, `python-dotenv>=1.0.0`, `dbt-core==1.12.7`, `dbt-postgres==1.11.0`, `sqlfluff==4.5.0`, `streamlit>=1.50.0`, `altair>=5.0.0`, `pytest>=8.0.0`
- **App runtime only ([`requirements-app.txt`](requirements-app.txt)):** lightweight subset installed on Render (`streamlit`, `altair`, `pandas`, `sqlalchemy`, `psycopg2-binary`, `python-dotenv`).

## Setup, run, and test commands (local reproduction / contingency)

These steps reproduce the entire stack locally from an empty database and serve as the documented local contingency if hosted services are asleep or unavailable:

```bash
# 1. Create virtual environment and install dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Configure environment variables (.env is gitignored)
cp .env.example .env
# Fill DB_* (loader/dbt owner) and APP_DB_* (analytics_reader + APP_DB_SSLMODE=prefer for localhost)

# 3. Create database, apply Phase 1 schema, and run idempotent ingestion
createdb dmql_phase1
psql -d dmql_phase1 -f schema.sql
.venv/bin/python ingest.py
.venv/bin/python verify.py

# 4. Build Phase 2 dbt star schema and run all 29 dbt tests
cd dbt
set -a; source ../.env; set +a
export DBT_PROFILES_DIR="$PWD"
../.venv/bin/dbt build
cd ..

# 5. Create/update the least-privilege read-only role
.venv/bin/python scripts/setup_readonly_role.py

# 6. Run SQL lint and Phase 3 security/query tests
.venv/bin/sqlfluff lint sql/
.venv/bin/pytest tests/test_app_db.py -v

# 7. Launch the Streamlit dashboard locally
.venv/bin/streamlit run app/dashboard.py
```

## Deployment on Render Free and cold starts

[`render.yaml`](render.yaml) configures a Python web service on Render Free:

- **Build command:** `pip install -r requirements-app.txt`
- **Start command:** `streamlit run app/dashboard.py --server.address=0.0.0.0 --server.port=$PORT --server.headless=true`
- **Health check:** `/_stcore/health`
- **Hosted database setup:** Provision a hosted PostgreSQL database (Render Postgres or Neon), load Phase 1 + Phase 2 + `analytics_reader` using [`scripts/bootstrap_hosted_db.sh`](scripts/bootstrap_hosted_db.sh) with admin `DB_*` credentials, then set `APP_DATABASE_URL` (the `analytics_reader` connection URL) and `APP_DB_SSLMODE=require` in Render's environment variables.
- **Cold starts:** Render Free web services sleep after 15 minutes with no HTTP traffic. The first request wakes the container and opens a fresh TLS connection pool (`30-60 s`), after which requests return quickly and hit the 5-minute `@st.cache_data` cache when filters repeat.

## Team roles and contributions record

See [`docs/contributions.md`](docs/contributions.md) for the full artifact mapping, pull request reviews, direct-merge notes, and weekly integration log.

| Team member | GitHub account | Contributions |
|---|---|---|
| Harsha | `HarshaLolabattu` | Phase 1 schema/ingestion/verification; Phase 2 analytical SQL queries (`sql/`), `EXPLAIN` performance study, GitHub Actions CI; Phase 3 Streamlit dashboard (`app/dashboard.py`), Render config (`render.yaml`, `requirements-app.txt`), `architecture.svg`, screenshots, and final README |
| Teja | `Teja-Kokku-25` | Phase 2 dbt star schema (`dbt/`), data quality tests, isolated CI fixtures, `star_schema.svg`; Phase 3 read-only role & least-privilege SQL (`sql/roles/`, `scripts/setup_readonly_role.py`), TLS/connection layer & parameterized queries (`app/db.py`, `app/queries.py`), and `pytest` security/integration test suite (`tests/test_app_db.py`) |

## AI disclosure

Minimal AI usage was limited to basic correctness checks, syntax reviews, and similar minor checks. All database schemas, SQL queries, application logic, and tests were built and verified directly against PostgreSQL.

## Final freeze checklist

After deploying on Render Free, paste the live service URL into the submission summary table above, commit and push on `main`, and freeze the final submission commit with an annotated tag:

```bash
git tag -a v1.0-final -m "Freeze final DMQL Phase 3 submission"
git push origin v1.0-final
```

---

# Phase 2: Analytical SQL and Automated Quality

## Submission summary

| Item | Location |
|---|---|
| Repository | https://github.com/HarshaLolabattu/DMQL-Harsha_Teja |
| CI workflow runs | https://github.com/HarshaLolabattu/DMQL-Harsha_Teja/actions/workflows/ci.yml |
| Star diagram | [`star_schema.svg`](star_schema.svg) (and Mermaid below) |
| dbt project | [`dbt/`](dbt/) |
| Test results (full data / CI fixture) | [`docs/evidence/full_data_dbt_build_pass.log`](docs/evidence/full_data_dbt_build_pass.log), [`docs/evidence/ci_fixture_dbt_build_pass.log`](docs/evidence/ci_fixture_dbt_build_pass.log) |
| Deliberate-failure evidence | [`docs/evidence/deliberate_failure_dbt_build.log`](docs/evidence/deliberate_failure_dbt_build.log) and CI job `dbt-catches-invalid-fixture` |
| Three analytical queries and outputs | [`sql/`](sql/), [`docs/results/`](docs/results/) |
| Performance note and linked plans | [`docs/performance_note.md`](docs/performance_note.md), [`docs/plans/`](docs/plans/) |

## Repository layout (Phase 2 additions)

```text
dbt/                      dbt project (profile: retail_analytics)
  models/staging/         _sources.yml + 7 staging views + docs/tests
  models/intermediate/    int_product_supplier_summary (collapses M:N supplier bridge)
  models/marts/           fct_order_items, dim_customers, dim_products, dim_date
  tests/                  5 singular SQL tests
  macros/                 generate_schema_name (schemas "staging" and "marts")
  profiles.yml            dev target (.env) and ci target (isolated container only)
ci/fixture.sql            small valid fixture (14 order lines) used by CI
ci/fixture_invalid.sql    deliberately invalid changes that dbt must catch
sql/                      three analytical queries (linted by SQLFluff)
sql/explain/              index DDL used in the EXPLAIN comparison
scripts/run_fixture_build.sh   reproduces CI locally (valid | invalid)
scripts/explain_benchmark.py   reproduces the plan and timing comparison
.github/workflows/ci.yml  CI: lint, dbt build on fixture, expected-failure job
docs/                     performance note, plans, query results, evidence logs
star_schema.svg           star diagram
```

## 1. Analytical model (dbt)

**Layers:**
1. **Sources** (`public.*`): the seven Phase 1 tables, declared in `models/staging/_sources.yml`. dbt never writes to `public`.
2. **Staging** (`staging.*`, views): one model per source table. These standardize names and types: `full_name` becomes `customer_name`, `created_at` becomes `customer_signup_date`, and `products.unit_price` becomes `list_price` so it can't be confused with the price charged on an order. Values are trimmed and lower- or upper-cased, and `stg_order_items` adds a single-column `order_item_key`.
3. **Intermediate** (`staging.int_product_supplier_summary`, view): one row per product, with supplier count, cheapest and average supply cost, lead times, and the preferred (cheapest) supplier, picked with `row_number()`.
4. **Marts** (`marts.*`, tables): one fact table and three dimensions.

### Star schema

![Star schema](star_schema.svg)

```mermaid
erDiagram
    dim_customers ||--o{ fct_order_items : "customer_id"
    dim_products  ||--o{ fct_order_items : "product_id"
    dim_date      ||--o{ fct_order_items : "order_date_key"
    dim_date      |o--o{ fct_order_items : "shipped_date_key (role-playing, nullable)"

    fct_order_items {
        text order_item_key PK "order_id-product_id"
        int order_id "degenerate dimension"
        int product_id FK
        int customer_id FK
        int order_date_key FK
        int shipped_date_key FK "NULL if not shipped"
        text order_status
        bool is_cancelled
        int quantity "measure"
        numeric gross_amount "measure"
        numeric discount_amount "measure"
        numeric net_amount "measure"
        numeric est_cost_amount "measure"
        int days_to_ship "non-additive"
    }
    dim_customers {
        int customer_id PK
        text customer_name
        text customer_email
        text customer_city
        char customer_state
        date customer_signup_date
    }
    dim_products {
        int product_id PK
        text sku
        text product_name
        text category_name "denormalized from categories"
        numeric list_price
        bool is_discontinued
        int supplier_count "pre-aggregated"
        int preferred_supplier_id
        numeric min_supply_cost
        int preferred_supplier_lead_time_days
    }
    dim_date {
        int date_key PK "YYYYMMDD"
        date date_day
        date month_start_date
        int year_number
        int quarter_number
        bool is_weekend
    }
```

### Grain, measures and join paths

- **Fact grain:** one row in `marts.fct_order_items` per **order line**, meaning one product on one order (source key `order_id, product_id`). Full load: 1,000 rows; CI fixture: 14.
- **Measures:**

  | Measure | Definition |
  |---|---|
  | `quantity` | units on the line |
  | `gross_amount` | `quantity * unit_price` (the price charged on the order) |
  | `discount_amount` | `gross_amount * discount_pct / 100` |
  | `net_amount` | `gross_amount - discount_amount` (the revenue measure) |
  | `est_cost_amount` | `quantity * cheapest current supply cost` (an estimate; the source has no historical cost) |
  | `days_to_ship` | `shipped_date - order_date` (non-additive; average it, don't sum it) |

  Money values are rounded to cents per line.
- **Dimensions:**
  - `dim_customers`: one row per customer.
  - `dim_products`: one row per product, with the category denormalized in and the supplier summary attached.
  - `dim_date`: one row per day, whole months covering every order and ship date. It is role-playing: used once for order date and once for ship date.
  - `order_id` and `order_status` stay on the fact as degenerate attributes, because orders have no attributes beyond the customer and dates.
- **Join paths (all many-to-one):**
  - `fct.customer_id = dim_customers.customer_id`
  - `fct.product_id = dim_products.product_id`
  - `fct.order_date_key = dim_date.date_key`
  - `fct.shipped_date_key = dim_date.date_key`
- **Fanout and double counting:**
  - The only many-to-many in the source is products <-> suppliers, and every product has 2 suppliers in the data. Joining `product_suppliers` straight to order lines would duplicate every line and double revenue. Instead, `int_product_supplier_summary` collapses it to one row per product, which `dim_products` then joins 1:1.
  - Order-level metrics (orders per customer, average order value) are computed by first aggregating lines to order grain in a CTE (see Q2). They are never computed by averaging lines.
  - These rules are enforced by tests:
    - unique keys on every dimension and on `int_product_supplier_summary.product_id`;
    - relationship tests on every foreign key;
    - `assert_fct_no_fanout_or_loss`, which requires fact row count and total units to equal the source `order_items`.
- **Reconciliation with Phase 1:** the fact has 1,000 rows, 2,530 units and $116,859.23 gross revenue, all matching `verify.py` exactly. Net revenue is $115,057.90 against Phase 1's $115,058.05. The $0.15 gap is because the fact rounds each line's discount to cents, while `verify.py` summed unrounded values.

## 2. Tests and documentation

`dbt build` runs **29 configured data tests** (each generic test or singular SQL file counts once) plus 12 models. The full list is in [`docs/evidence/dbt_test_list.txt`](docs/evidence/dbt_test_list.txt).

| # | Purpose | Test(s) | Model |
|---|---|---|---|
| 1 | Key uniqueness | `unique` on `order_item_key`, `customer_id`, `product_id`, `date_key`, `int_product_supplier_summary.product_id`, `stg_categories.category_id` | fact, dims, staging |
| 2 | Non-nullness | `not_null` on the fact key, `order_id`, all three non-null FKs, `quantity`, `net_amount`; on every dimension PK; on `dim_products.category_name`, `int_product_supplier_summary.product_id`, `stg_categories.category_id` | fact, dims, staging |
| 3 | Relationships | `relationships`: `customer_id` -> `dim_customers`, `product_id` -> `dim_products`, `order_date_key` and `shipped_date_key` -> `dim_date` | fact |
| 4 | Business rule: valid status | `accepted_values` on `order_status` (`pending`, `paid`, `shipped`, `cancelled`) | fact |
| 5 | Business rule: positive margin | `assert_supply_cost_below_list_price`: no supplier may cost us as much as our list price. This spans two tables, so no CHECK constraint can express it. | staging |
| 6 | Business rule: order after signup | `assert_orders_not_before_customer_signup` | fact / dim_customers |
| 7 | Business rule: amounts consistent | `assert_net_amount_consistent`: `0 <= net <= gross` and `gross - discount = net` | fact |
| 8 | **Expected nonzero fact-row count** | `assert_fct_order_items_expected_row_count`: fails if the count is 0 or differs from `var('expected_fct_order_items_rows')`. The default is 1000 (full load); CI passes 14 for the fixture. | fact |
| 9 | Fanout / no lost rows | `assert_fct_no_fanout_or_loss`: fact rows and units equal source `order_items` | fact vs source |

**Results:**
- Full data: `PASS=41 WARN=0 ERROR=0` ([log](docs/evidence/full_data_dbt_build_pass.log)).
- CI fixture: `PASS=41` ([log](docs/evidence/ci_fixture_dbt_build_pass.log)).

**Deliberate failure.** [`ci/fixture_invalid.sql`](ci/fixture_invalid.sql) is applied on top of the valid fixture. It makes two changes that still satisfy every PostgreSQL constraint:
1. It sets supplier 1's cost for the USB-C Hub to $39.00, above its $34.50 list price.
2. It moves order 1005 to 2025-06-15, before customer 4 signed up on 2025-06-30.

`dbt test` then reports ([log](docs/evidence/deliberate_failure_dbt_build.log)):

```text
5 of 29 FAIL 2 assert_orders_not_before_customer_signup ... [FAIL 2]
6 of 29 FAIL 1 assert_supply_cost_below_list_price ........ [FAIL 1]
Done. PASS=27 WARN=0 ERROR=2 SKIP=0 TOTAL=29
```

The row-count and fanout tests still pass, because the changes alter no row counts.

The invalid data only ever exists in the throwaway `dmql_ci` database. The script drops it afterwards, and the live database and the submitted fixture contain valid data only. CI repeats this check on every run in the separate `dbt-catches-invalid-fixture` job, which succeeds only if dbt fails.

**Documentation.** Every source, staging, intermediate and mart model is described in YAML, along with every fact column and every key and important dimension column. Run `dbt docs generate && dbt docs serve` to browse it with the lineage graph. CI also generates the docs and uploads them as the `dbt-artifacts` artifact.

## 3. Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on **pull requests to `main`** and **pushes to `main`** (plus manual dispatch). It has three jobs:

| Job | What it does |
|---|---|
| `lint-sql` | `sqlfluff lint sql/` (PostgreSQL dialect, raw templater, config in [`.sqlfluff`](.sqlfluff)) |
| `dbt-build` | Starts an empty `postgres:16` service container, applies `schema.sql`, loads `ci/fixture.sql`, then runs `dbt debug`, `dbt build --vars '{expected_fct_order_items_rows: 14}'` and `dbt docs generate` |
| `dbt-catches-invalid-fixture` | Same isolated setup plus `ci/fixture_invalid.sql`; passes only if dbt tests fail |

**CI never targets the live database:**
- No database secrets exist in the workflow.
- The dbt `ci` target is hard-wired to `localhost:5432` inside the runner, and its database name comes from `DBT_CI_ISOLATED_DB`. That variable has no default and is set only by the workflow; without it, dbt stops with `Env var required but not provided`.
- `scripts/run_fixture_build.sh` also refuses to run if the fixture database name equals the live `DB_NAME`.

## 4. Analytical SQL

All three queries read the marts. Each file's header comment states the question and how its measures are defined. Outputs on the full data are in [`docs/results/`](docs/results/). Across the set they use joins, aggregation, CTEs and window functions (`LAG`, `SUM OVER`, `RANK`, `DENSE_RANK`).

| Query | Question | Techniques |
|---|---|---|
| [Q1](sql/q1_monthly_category_revenue.sql) | How does net revenue per category change month over month, and what share of each month does each category take? | 2 joins, aggregation, 2 CTEs, `SUM() OVER (PARTITION BY month)`, `LAG()` |
| [Q2](sql/q2_customer_value_ranking.sql) | Who are the most valuable customers overall and within their state? | 3 CTEs (line -> order -> customer grain), join, `RANK()` (x2), `SUM() OVER ()` |
| [Q3](sql/q3_product_margin_by_category.sql) | Which products earn the most estimated margin in each category, and how fast can their preferred supplier restock? | join, aggregation, 2 CTEs, `DENSE_RANK()` top 3 per category |

All three exclude cancelled orders (`where not is_cancelled`).

**Interpretation:**

- **Q1 (36 rows: 6 categories x 6 months)**
  - Electronics is the largest category in every month. Its monthly revenue share peaks in August at 39.0% ($6,427.94, +60.3% over July), while total revenue peaks slightly higher in September at $6,461.24 (+0.5% MoM, 34.0% share).
  - In October Electronics fell 50.9% and Health & Personal Care rose 64.2% to second place. November recovered across most categories (Outdoor & Sports +72.5%).
  - Every category falls sharply in December, but only because the data ends on 2025-12-14. December is a partial month, so its MoM change is not a real decline.
- **Q2 (top 15)**
  - 125 of 150 customers have non-cancelled revenue, and the top 15 account for 26.9% of it.
  - The leader, customer 71 in Oregon, spent $2,251.99 over 3 orders, an average order value of $750.66.
  - Average order value comes from the order-level CTE. Averaging lines directly would understate it, because multi-line orders would count several times.
  - `rank_in_state` shows that several states (OR, MN, TX, GA) place two or three customers in the overall top 15.
  - Some customer names repeat (synthetic data), so `customer_id` is the identifier.
- **Q3 (top 3 per category, 18 rows)**
  - The 27-inch Monitor ($3,337.50) and the Ergonomic Desk Chair ($3,223.80) have the highest estimated margin.
  - Estimated margin % only ranges from 42.8% to 45.0%. In this dataset every cheapest supply cost is about 45% below list price (rounded to cents, 44.96%-45.04%), so the ranking is driven by sales volume, and the small differences in % come from the 10% line discounts.
  - Costs are current supplier costs, not historical, so margin is an estimate.

These queries are written to serve as the data layer for the application in later phases.

## 5. Query performance

See the **[performance note](docs/performance_note.md)** (about 1.5 pages, with links to every plan).

**Summary:**
- I investigated Q2 with `EXPLAIN (ANALYZE, BUFFERS)` after running `VACUUM ANALYZE`.
- The fact table is 15 pages (120 kB), and the planner's Seq Scan is the correct plan.
- A justified partial covering index (`customer_id, order_id, order_date INCLUDE net_amount WHERE NOT is_cancelled`) was:
  - **rejected by the planner** (cost 35.49 against 25.00);
  - when forced, it read 6 pages instead of 15, with 0 heap fetches.
- Median of 5 runs:

  | Version | Median ms |
  |---|---:|
  | A: no index | 0.601 |
  | B: index available | 0.624 |
  | C: index forced | 0.560 |

  The differences are within noise (less than A's run-to-run spread). Results are identical across all versions.
- A cold cache right after restarting PostgreSQL took 7.20 ms vs 0.60 ms on the warm second run (roughly 12x slower), showing that caching dominates at this scale.
- Conclusion: no index was added to the model. Caching and data size matter more than access path at this scale.

## 6. How to reproduce (evaluator steps)

```bash
# 0. Python environment (Phase 1 + dbt + SQLFluff)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Phase 1 database (see Phase 1 section): .env, createdb, schema.sql, ingest.py
cp .env.example .env          # fill DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
createdb dmql_phase1
psql -d dmql_phase1 -f schema.sql
python ingest.py

# 2. dbt: debug, build (models + 29 tests), docs
cd dbt
set -a; source ../.env; set +a     # dbt reads the same DB_* variables
export DBT_PROFILES_DIR="$PWD"
dbt debug
dbt build                           # expects PASS=41
dbt docs generate && dbt docs serve # optional: browse docs + lineage
cd ..

# 3. Analytical queries and lint
psql -d dmql_phase1 -f sql/q1_monthly_category_revenue.sql
psql -d dmql_phase1 -f sql/q2_customer_value_ranking.sql
psql -d dmql_phase1 -f sql/q3_product_margin_by_category.sql
sqlfluff lint sql/

# 4. Plan comparison (writes docs/plans/*, drops the index afterwards)
python scripts/explain_benchmark.py --runs 5

# 5. Reproduce CI locally against a THROWAWAY database (never the live one)
#    PG* variables must point at a server where you may create/drop dmql_ci.
PGUSER=postgres PGPASSWORD=postgres scripts/run_fixture_build.sh          # valid: PASS=41
PGUSER=postgres PGPASSWORD=postgres scripts/run_fixture_build.sh invalid  # must FAIL 2 tests
```

Rerunning is safe:
- `ingest.py` upserts.
- dbt rebuilds views and tables from the sources on every `dbt build`.
- The fixture script drops and recreates `dmql_ci` each time.

Tested with PostgreSQL 14 (local) and PostgreSQL 16 (CI), Python 3.12/3.13, dbt-core 1.12.7, dbt-postgres 1.11.0 and SQLFluff 4.5.0.

---

# DMQL Phase 1: Relational Modeling and Ingestion

## 1. Domain and Source Subset

This project models a retail order and supplier catalog domain. The raw input consists of two flat CSV files in `data/`:

- `data/orders_export.csv` (1,007 rows): Denormalized order line items combining customer attributes, order headers, product attributes, categories, and line-level pricing.
- `data/supplier_catalog.csv` (124 rows): Product-to-supplier sourcing records containing supplier contact details, wholesale supply costs, and lead times.

Rather than copying the flat CSV structure, the schema decomposes the data into seven normalized relations in PostgreSQL (`schema.sql`).

---

## 2. Entity-Relationship Diagram (ERD)

See [`erd.svg`](erd.svg) for the standalone diagram.

![ERD](erd.svg)

```mermaid
erDiagram
    categories ||--o{ products : "categorizes"
    products ||--|{ product_suppliers : "sourced_via"
    suppliers ||--o{ product_suppliers : "supplies"
    customers ||--o{ orders : "places"
    orders ||--|{ order_items : "contains"
    products ||--o{ order_items : "ordered_in"

    categories {
        int category_id PK
        varchar category_name UK "NOT NULL"
    }
    customers {
        int customer_id PK
        varchar full_name "NOT NULL"
        varchar email UK "NOT NULL"
        varchar city "NOT NULL"
        char state "NOT NULL, LEN=2"
        date created_at "NOT NULL"
    }
    suppliers {
        int supplier_id PK
        varchar supplier_name "NOT NULL"
        varchar contact_email UK "NOT NULL"
        varchar country "NOT NULL"
    }
    products {
        int product_id PK
        varchar sku UK "NOT NULL"
        varchar product_name "NOT NULL"
        int category_id FK "NOT NULL"
        numeric unit_price "NOT NULL, > 0"
        boolean discontinued "NOT NULL"
    }
    product_suppliers {
        int product_id PK,FK
        int supplier_id PK,FK
        numeric supply_cost "NOT NULL, > 0"
        int lead_time_days "NOT NULL, >= 1"
    }
    orders {
        int order_id PK
        int customer_id FK "NOT NULL"
        date order_date "NOT NULL"
        date shipped_date "NULLABLE"
        varchar status "NOT NULL"
    }
    order_items {
        int order_id PK,FK
        int product_id PK,FK
        int quantity "NOT NULL, > 0"
        numeric unit_price "NOT NULL, > 0"
        numeric discount_pct "NOT NULL, 0..100"
    }
```

### Resolved Many-to-Many Relationships

1. **Orders to Products (`order_items`)**: One order can contain multiple products (`1..*`), and one product can appear in zero or many orders (`0..*`). Resolved via `order_items` with composite primary key `(order_id, product_id)` and line-item attributes `quantity`, `unit_price`, and `discount_pct`.
2. **Products to Suppliers (`product_suppliers`)**: One product is sourced from one or more suppliers (`1..*`), and a supplier can supply multiple products (`0..*`). Resolved via `product_suppliers` with composite primary key `(product_id, supplier_id)` and relationship attributes `supply_cost` and `lead_time_days`.

---

## 3. Design Note: Functional Dependencies, 3NF, and Constraints

### Functional Dependencies

In the raw exports, several functional dependencies hold across mixed attributes:

1. `category_id -> category_name` and `category_name -> category_id`
2. `customer_id -> full_name, email, city, state, created_at` and `email -> customer_id`
3. `supplier_id -> supplier_name, contact_email, country` and `contact_email -> supplier_id`
4. `product_id -> sku, product_name, category_id, catalog_unit_price, discontinued` and `sku -> product_id`
5. `(product_id, supplier_id) -> supply_cost, lead_time_days`
6. `order_id -> customer_id, order_date, shipped_date, status`
7. `(order_id, product_id) -> quantity, item_unit_price, discount_pct`

### Why the Tables Satisfy 3NF

- **1NF**: Every column holds atomic values, and repeating groups are removed.
- **2NF (No partial dependencies)**:
  - `categories`, `customers`, `suppliers`, `products`, and `orders` have single-column primary keys, so partial dependency cannot occur.
  - In `order_items(order_id, product_id)`, `quantity`, `unit_price`, and `discount_pct` depend on both `order_id` and `product_id`. Order-level attributes (`order_date`, `customer_id`) and product-level attributes (`product_name`, `category_id`) were moved to `orders` and `products`.
  - In `product_suppliers(product_id, supplier_id)`, `supply_cost` and `lead_time_days` depend on the specific product-supplier pair, while supplier contact details live in `suppliers`.
- **3NF (No transitive dependencies)**:
  - Moving `category_name` into `categories` removes `product_id -> category_id -> category_name` from `products`.
  - Moving customer attributes into `customers` removes `order_id -> customer_id -> (full_name, email, city, state)` from `orders`.
  - Storing `order_items.unit_price` alongside `products.unit_price` does not violate 3NF: `products.unit_price` is the current catalog price (`product_id -> unit_price`), while `order_items.unit_price` records the historical price charged on that specific order (`(order_id, product_id) -> unit_price`).

### Constraints and Valid Exceptions

- **Keys and Uniqueness**: Every table defines a `PRIMARY KEY`. Natural identifiers (`categories.category_name`, `customers.email`, `suppliers.contact_email`, `products.sku`) have `UNIQUE NOT NULL` constraints.
- **Valid Exceptions**:
  - `orders.shipped_date` allows `NULL` because orders with status `pending`, `paid`, or `cancelled` have not shipped. A table `CHECK` constraint enforces that `shipped_date IS NOT NULL AND shipped_date >= order_date` when `status = 'shipped'`, and `shipped_date IS NULL` otherwise.
  - `customers.full_name`, `customers.city`, and `suppliers.supplier_name` are not marked `UNIQUE` because different customers can share names or cities, and a supplier may operate separate regional divisions with distinct email addresses.

---

## 4. Data Cleaning, Rejection Counts, and Safe Rerun Strategy

### Validation and Cleaning Summary (`ingest.py`)

| Source File | Rows Read | Valid Rows | Rejected Rows | Corrections Applied | Rejection Reasons |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `orders_export.csv` | 1,007 | 1,000 | 7 | `customer_email_normalized`: 40<br>`customer_state_uppercased`: 49<br>`missing_discount_defaulted_zero`: 123 | `duplicate_order_item_key`: 1<br>`missing_or_invalid_identifier`: 1<br>`non_positive_quantity`: 1<br>`non_positive_unit_price`: 1<br>`shipped_date_before_order_date_or_missing`: 1<br>`invalid_order_status`: 1<br>`discount_out_of_range`: 1 |
| `supplier_catalog.csv` | 124 | 120 | 4 | `supplier_email_normalized`: 1 | `duplicate_product_supplier_key`: 1<br>`unreferenced_product_id`: 1<br>`non_positive_supply_cost`: 1<br>`invalid_lead_time_days`: 1 |

### Safe Repeat Execution

`ingest.py` uses SQLAlchemy and PostgreSQL `INSERT ... ON CONFLICT (<pk>) DO UPDATE` statements inside a single transaction (`with engine.begin() as conn:`). Parent tables (`categories`, `customers`, `suppliers`, `products`) are upserted before child tables (`product_suppliers`, `orders`, `order_items`). `to_sql(if_exists="replace")` is never used, preserving all DDL types, keys, indexes, and constraints.

---

## 5. Run Commands

```bash
# 1. Set up Python environment and install dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Configure environment variables
cp .env.example .env
# Edit .env with local PostgreSQL settings (e.g., DB_HOST=localhost, DB_PORT=5432, DB_NAME=dmql_phase1, DB_USER=sri)

# 3. Create empty database and apply schema
createdb -h localhost dmql_phase1
psql -h localhost -d dmql_phase1 -f schema.sql

# 4. Run ingestion (Run 1) and verify
.venv/bin/python ingest.py
.venv/bin/python verify.py

# 5. Rerun ingestion (Run 2) and verify idempotency
.venv/bin/python ingest.py
.venv/bin/python verify.py
```

---

## 6. Verification and Rerun Evidence

Both Run 1 and Run 2 produce identical outputs from `ingest.py` and `verify.py`:

### Ingestion Output (Run 1 and Run 2)

```text
=== Ingestion Summary ===
orders_export.csv:    read=1007, valid=1000, rejected=7
  [corrected] customer_email_normalized: 40
  [corrected] customer_state_uppercased: 49
  [corrected] missing_discount_defaulted_zero: 123
  [rejected]  duplicate_order_item_key: 1
  [rejected]  missing_or_invalid_identifier: 1
  [rejected]  non_positive_quantity: 1
  [rejected]  non_positive_unit_price: 1
  [rejected]  shipped_date_before_order_date_or_missing: 1
  [rejected]  invalid_order_status: 1
  [rejected]  discount_out_of_range: 1
supplier_catalog.csv: read=124, valid=120, rejected=4
  [corrected] supplier_email_normalized: 1
  [rejected]  duplicate_product_supplier_key: 1
  [rejected]  unreferenced_product_id: 1
  [rejected]  non_positive_supply_cost: 1
  [rejected]  invalid_lead_time_days: 1

=== Upserted Table Counts (Parent -> Child Order) ===
  1. categories:        6
  2. customers:         150
  3. suppliers:         12
  4. products:          60
  5. product_suppliers: 120
  6. orders:            500
  7. order_items:       1000
```

### Verification Output (`verify.py` after Run 1 and Run 2)

```text
=== 1. Table Row Counts ===
table_name        | row_count
------------------+----------
categories        | 6        
customers         | 150      
suppliers         | 12       
products          | 60       
product_suppliers | 120      
orders            | 500      
order_items       | 1000     

=== 2. Duplicate-Key Checks (Expected: 0) ===
check_name               | violations
-------------------------+-----------
dup_categories_pk        | 0         
dup_customers_email      | 0         
dup_products_sku         | 0         
dup_order_items_pk       | 0         
dup_product_suppliers_pk | 0         

=== 3. Referential Integrity Checks (Expected: 0) ===
check_name                 | violations
---------------------------+-----------
orphan_products_category   | 0         
orphan_orders_customer     | 0         
orphan_order_items_order   | 0         
orphan_order_items_product | 0         
orphan_ps_product          | 0         
orphan_ps_supplier         | 0         

=== 4. Domain-Quality Checks (Expected: 0) ===
check_name                  | violations
----------------------------+-----------
invalid_price_or_qty        | 0         
invalid_ship_dates          | 0         
supply_cost_vs_retail_price | 0         

=== 5. Order Item Key & Measure Summary ===
order_item_rows | min_order_id | max_order_id | total_units_sold | gross_revenue | net_revenue
----------------+--------------+--------------+------------------+---------------+------------
1000            | 1001         | 1500         | 2530             | 116859.23     | 115058.05  

=== 6. Supplier Link Key & Measure Summary ===
supplier_link_rows | total_supply_cost | total_lead_time_days
-------------------+-------------------+---------------------
120                | 3235.39           | 1244                
```
