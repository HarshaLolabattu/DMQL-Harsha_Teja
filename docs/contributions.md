# Contributions and Integration Notes

This record tracks team responsibilities, artifacts, pull request reviews, and weekly integration notes across Phases 1, 2, and 3.

## Team Members

- **Harsha** (`HarshaLolabattu`)
- **Teja** (`Teja-Kokku-25`)

---

## Contributions by Phase and Artifact

| Phase | Owner | GitHub Account | Commits / PRs | Key Artifacts |
|---|---|---|---|---|
| Phase 1: Schema & Ingestion | Harsha | `HarshaLolabattu` | `022cd35` | `schema.sql`, `erd.svg`, `ingest.py`, `verify.py`, `verify.sql`, Phase 1 `README.md` |
| Phase 2: dbt Star Schema & Fixtures | Teja | `Teja-Kokku-25` | `a7d475d` | `dbt/` (12 models, 29 tests), `ci/fixture.sql`, `ci/fixture_invalid.sql`, `scripts/run_fixture_build.sh`, `star_schema.svg` |
| Phase 2: Analytical SQL, EXPLAIN & CI | Harsha (reviewed & merged by Teja) | `HarshaLolabattu` / `Teja-Kokku-25` | `d7894ce`, PR #1 (`dd32c8f`) | `sql/q1..q3`, `sql/explain/`, `scripts/explain_benchmark.py`, `docs/performance_note.md`, `docs/plans/`, `docs/results/`, `.github/workflows/ci.yml`, `.sqlfluff`, Phase 2 `README.md` |
| Phase 3 (Part 1): Security, Role & Queries | Teja | `Teja-Kokku-25` | `e5d807f` | `.env.example`, `sql/roles/setup_readonly_role.sql`, `scripts/setup_readonly_role.py`, `app/db.py`, `app/queries.py`, `tests/test_app_db.py` |
| Phase 3 (Part 2): Dashboard, Deploy & Docs | Harsha | `HarshaLolabattu` | `bc57733`, `ef7f560` | `app/dashboard.py`, `render.yaml`, `requirements.txt`, `requirements-app.txt`, `.streamlit/config.toml`, `scripts/bootstrap_hosted_db.sh`, `architecture.svg`, `docs/screenshots/`, CI `test-app` job, final `README.md` |
| Teamwork & dbt Grant Fix | Teja (reviewed & merged by Harsha) | `Teja-Kokku-25` / `HarshaLolabattu` | PR #2 | `dbt/macros/grant_app_readonly.sql`, `dbt/dbt_project.yml`, `docs/contributions.md`, `README.md` link |

---

## Issues, Branches, and Pull Request Reviews

| Item | Branch / Link | Owner | Reviewer | Notes |
|---|---|---|---|---|
| Phase 2 analytical SQL, EXPLAIN study, CI | `phase2-sql-performance-ci` (PR #1, commit `dd32c8f`) | Harsha (`HarshaLolabattu`) | Teja (`Teja-Kokku-25`) | Reviewed query grain (order-level CTE in Q2), EXPLAIN benchmark reproducibility, and CI workflow isolation before merging to `main` |
| dbt grant preservation & teamwork record | `fix/dbt-grants-and-contributions` (PR #2) | Teja (`Teja-Kokku-25`) | Harsha (`HarshaLolabattu`) | Preserved `analytics_reader` `SELECT` grants across `dbt build` table rebuilds via on-run-end macro and verified teamwork record before merging to `main` |

*(Update issue numbers in this table if linking GitHub Issues created on the repository.)*

### Explanation of Direct Merges to `main`

- **Phase 1 (`022cd35`):** Initial project bootstrap setting up the base repository structure, 3NF DDL, and ingestion scripts before branch workflows were needed.
- **Phase 2 base dbt scaffold (`a7d475d`):** Committed directly to establish the shared `dbt/` directory and CI fixtures so PR #1 (`phase2-sql-performance-ci`) could build and lint directly against `marts.*`.
- **Phase 3 (`e5d807f`, `bc57733`, `ef7f560`):** Committed sequentially after pair-testing the read-only database role, pytest suite, and Streamlit dashboard locally, followed by a scoped CI environment-variable fix (`ef7f560`) to restore green GitHub Actions checks. Substantive feature work going forward uses branches and PR reviews.

---

## Weekly Integration Notes

- **Nov 15 (Phase 1 handoff):** Finalized the 7-table 3NF schema in `schema.sql` and confirmed idempotent reruns in `ingest.py` (`1,007 -> 1,000` valid order items, `124 -> 120` valid supplier links) with zero orphan or check-constraint violations in `verify.py`.
- **Nov 24 (Phase 2 star schema alignment):** Mapped `public.*` to `staging.*` views and `marts.*` tables. Collapsed the product-supplier M:N bridge in `int_product_supplier_summary` so joining `dim_products` never fans out `fct_order_items`. Reconciled fact totals against Phase 1 (`$116,859.23` gross, `2,530` units, `$0.15` net rounding difference documented).
- **Dec 1 (Phase 2 CI & EXPLAIN integration - PR #1):** Integrated Q1-Q3 SQL queries, SQLFluff linting, and isolated `dmql_ci` fixture builds in GitHub Actions. Teja reviewed the Q2 order-level CTE and the EXPLAIN benchmark note showing sequential scan beats the partial covering index on the 15-page fact table.
- **Dec 8 (Phase 3 security & app boundary):** Agreed on strict credential separation (`DB_*` for loader/dbt only vs. `APP_DATABASE_URL` / `APP_DB_*` for the app). Tightened `analytics_reader` grants to `SELECT` only on `marts.fct_order_items`, `marts.dim_date`, and `marts.dim_products` (denying `marts.dim_customers`, `public.*`, and `staging.*`).
- **Dec 15 (Final UI, CI fix & demo prep):** Verified live Streamlit filtering (`@st.cache_data` TTL 300 s), resolved the CI `test-app` `DB_NAME` guard conflict (`ef7f560`), captured dashboard screenshots, and prepared the 6-8 minute team walkthrough.
