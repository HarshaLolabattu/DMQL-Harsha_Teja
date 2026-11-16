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
