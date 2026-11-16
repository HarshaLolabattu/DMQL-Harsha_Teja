import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, MetaData
from sqlalchemy.dialects.postgresql import insert

VALID_STATUSES = {"pending", "paid", "shipped", "cancelled"}


def get_engine():
    load_dotenv()
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    dbname = os.getenv("DB_NAME", "dmql_phase1")
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "")
    auth = f"{user}:{password}" if password else user
    url = f"postgresql+psycopg2://{auth}@{host}:{port}/{dbname}"
    return create_engine(url)


def upsert_table(conn, table, rows, pk_cols):
    if not rows:
        return 0
    stmt = insert(table).values(rows)
    update_cols = {
        col.name: stmt.excluded[col.name]
        for col in table.columns
        if col.name not in pk_cols
    }
    if update_cols:
        stmt = stmt.on_conflict_do_update(index_elements=pk_cols, set_=update_cols)
    else:
        stmt = stmt.on_conflict_do_nothing(index_elements=pk_cols)
    conn.execute(stmt)
    return len(rows)


def clean_and_validate_orders(csv_path: Path):
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    total_raw = len(df)
    corrections = {
        "customer_email_normalized": 0,
        "customer_state_uppercased": 0,
        "missing_discount_defaulted_zero": 0,
    }
    rejections = {}

    def reject(reason):
        rejections[reason] = rejections.get(reason, 0) + 1

    valid_rows = []
    seen_order_items = set()

    for _, row in df.iterrows():
        # 1. Validate required identifiers
        try:
            order_id = int(row["order_id"])
            customer_id = int(row["customer_id"])
            product_id = int(row["product_id"])
            category_id = int(row["category_id"])
        except ValueError:
            reject("missing_or_invalid_identifier")
            continue

        # 2. Check duplicate (order_id, product_id)
        item_key = (order_id, product_id)
        if item_key in seen_order_items:
            reject("duplicate_order_item_key")
            continue

        # 3. Validate numeric measures
        try:
            quantity = int(row["quantity"])
            catalog_price = round(float(row["catalog_unit_price"]), 2)
            item_price = round(float(row["item_unit_price"]), 2)
        except ValueError:
            reject("non_numeric_quantity_or_price")
            continue

        if quantity <= 0:
            reject("non_positive_quantity")
            continue
        if catalog_price <= 0 or item_price <= 0:
            reject("non_positive_unit_price")
            continue

        # Correct missing discount_pct -> 0.00
        raw_disc = row["discount_pct"].strip()
        if raw_disc == "":
            discount_pct = 0.00
            corrections["missing_discount_defaulted_zero"] += 1
        else:
            try:
                discount_pct = round(float(raw_disc), 2)
            except ValueError:
                reject("invalid_discount_format")
                continue

        if not (0.0 <= discount_pct <= 100.0):
            reject("discount_out_of_range")
            continue

        # 4. Validate status and dates
        status = row["status"].strip().lower()
        if status not in VALID_STATUSES:
            reject("invalid_order_status")
            continue

        try:
            order_date = pd.to_datetime(row["order_date"], format="%Y-%m-%d").date()
            created_at = pd.to_datetime(row["customer_created_at"], format="%Y-%m-%d").date()
        except ValueError:
            reject("invalid_date_format")
            continue

        raw_shipped = row["shipped_date"].strip()
        if raw_shipped == "":
            shipped_date = None
        else:
            try:
                shipped_date = pd.to_datetime(raw_shipped, format="%Y-%m-%d").date()
            except ValueError:
                reject("invalid_shipped_date_format")
                continue

        if status == "shipped" and (shipped_date is None or shipped_date < order_date):
            reject("shipped_date_before_order_date_or_missing")
            continue
        if status != "shipped" and shipped_date is not None:
            reject("non_shipped_order_has_shipped_date")
            continue

        # 5. Normalize customer email and state code
        raw_email = row["customer_email"]
        norm_email = raw_email.strip().lower()
        if raw_email != norm_email:
            corrections["customer_email_normalized"] += 1

        raw_state = row["customer_state"].strip()
        norm_state = raw_state.upper()
        if len(norm_state) != 2:
            reject("invalid_state_code")
            continue
        if raw_state != norm_state:
            corrections["customer_state_uppercased"] += 1

        discontinued = row["discontinued"].strip().lower() == "true"

        seen_order_items.add(item_key)
        valid_rows.append({
            "order_id": order_id,
            "order_date": order_date,
            "shipped_date": shipped_date,
            "status": status,
            "customer_id": customer_id,
            "customer_name": row["customer_name"].strip(),
            "customer_email": norm_email,
            "customer_city": row["customer_city"].strip(),
            "customer_state": norm_state,
            "customer_created_at": created_at,
            "product_id": product_id,
            "sku": row["sku"].strip(),
            "product_name": row["product_name"].strip(),
            "category_id": category_id,
            "category_name": row["category_name"].strip(),
            "catalog_unit_price": catalog_price,
            "discontinued": discontinued,
            "quantity": quantity,
            "item_unit_price": item_price,
            "discount_pct": discount_pct,
        })

    return total_raw, valid_rows, corrections, rejections


def clean_and_validate_suppliers(csv_path: Path, valid_product_ids: set):
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    total_raw = len(df)
    corrections = {"supplier_email_normalized": 0}
    rejections = {}

    def reject(reason):
        rejections[reason] = rejections.get(reason, 0) + 1

    valid_rows = []
    seen_pairs = set()

    for _, row in df.iterrows():
        try:
            supplier_id = int(row["supplier_id"])
            product_id = int(row["product_id"])
        except ValueError:
            reject("missing_or_invalid_identifier")
            continue

        pair_key = (product_id, supplier_id)
        if pair_key in seen_pairs:
            reject("duplicate_product_supplier_key")
            continue

        if product_id not in valid_product_ids:
            reject("unreferenced_product_id")
            continue

        try:
            supply_cost = round(float(row["supply_cost"]), 2)
            lead_time_days = int(row["lead_time_days"])
        except ValueError:
            reject("non_numeric_cost_or_lead_time")
            continue

        if supply_cost <= 0:
            reject("non_positive_supply_cost")
            continue
        if lead_time_days < 1:
            reject("invalid_lead_time_days")
            continue

        raw_email = row["contact_email"]
        norm_email = raw_email.strip().lower()
        if raw_email != norm_email:
            corrections["supplier_email_normalized"] += 1

        seen_pairs.add(pair_key)
        valid_rows.append({
            "supplier_id": supplier_id,
            "supplier_name": row["supplier_name"].strip(),
            "contact_email": norm_email,
            "country": row["country"].strip(),
            "product_id": product_id,
            "supply_cost": supply_cost,
            "lead_time_days": lead_time_days,
        })

    return total_raw, valid_rows, corrections, rejections


def main():
    base_dir = Path(__file__).resolve().parent
    orders_csv = base_dir / "data" / "orders_export.csv"
    suppliers_csv = base_dir / "data" / "supplier_catalog.csv"

    raw_orders_cnt, valid_orders, ord_corr, ord_rej = clean_and_validate_orders(orders_csv)

    # Extract normalized parent entities from validated order rows
    categories_map = {}
    customers_map = {}
    products_map = {}
    orders_map = {}
    order_items_list = []

    for r in valid_orders:
        categories_map[r["category_id"]] = {
            "category_id": r["category_id"],
            "category_name": r["category_name"],
        }
        customers_map[r["customer_id"]] = {
            "customer_id": r["customer_id"],
            "full_name": r["customer_name"],
            "email": r["customer_email"],
            "city": r["customer_city"],
            "state": r["customer_state"],
            "created_at": r["customer_created_at"],
        }
        products_map[r["product_id"]] = {
            "product_id": r["product_id"],
            "sku": r["sku"],
            "product_name": r["product_name"],
            "category_id": r["category_id"],
            "unit_price": r["catalog_unit_price"],
            "discontinued": r["discontinued"],
        }
        orders_map[r["order_id"]] = {
            "order_id": r["order_id"],
            "customer_id": r["customer_id"],
            "order_date": r["order_date"],
            "shipped_date": r["shipped_date"],
            "status": r["status"],
        }
        order_items_list.append({
            "order_id": r["order_id"],
            "product_id": r["product_id"],
            "quantity": r["quantity"],
            "unit_price": r["item_unit_price"],
            "discount_pct": r["discount_pct"],
        })

    raw_supp_cnt, valid_suppliers, supp_corr, supp_rej = clean_and_validate_suppliers(
        suppliers_csv, set(products_map.keys())
    )

    suppliers_map = {}
    product_suppliers_list = []
    for r in valid_suppliers:
        suppliers_map[r["supplier_id"]] = {
            "supplier_id": r["supplier_id"],
            "supplier_name": r["supplier_name"],
            "contact_email": r["contact_email"],
            "country": r["country"],
        }
        product_suppliers_list.append({
            "product_id": r["product_id"],
            "supplier_id": r["supplier_id"],
            "supply_cost": r["supply_cost"],
            "lead_time_days": r["lead_time_days"],
        })

    engine = get_engine()
    meta = MetaData()
    meta.reflect(bind=engine)

    # Transactional upsert in parent-before-child order
    with engine.begin() as conn:
        n_cat = upsert_table(conn, meta.tables["categories"], list(categories_map.values()), ["category_id"])
        n_cust = upsert_table(conn, meta.tables["customers"], list(customers_map.values()), ["customer_id"])
        n_supp = upsert_table(conn, meta.tables["suppliers"], list(suppliers_map.values()), ["supplier_id"])
        n_prod = upsert_table(conn, meta.tables["products"], list(products_map.values()), ["product_id"])
        n_ps = upsert_table(conn, meta.tables["product_suppliers"], product_suppliers_list, ["product_id", "supplier_id"])
        n_ord = upsert_table(conn, meta.tables["orders"], list(orders_map.values()), ["order_id"])
        n_oi = upsert_table(conn, meta.tables["order_items"], order_items_list, ["order_id", "product_id"])

    print("=== Ingestion Summary ===")
    print(f"orders_export.csv:    read={raw_orders_cnt}, valid={len(valid_orders)}, rejected={sum(ord_rej.values())}")
    for k, v in ord_corr.items():
        print(f"  [corrected] {k}: {v}")
    for k, v in ord_rej.items():
        print(f"  [rejected]  {k}: {v}")

    print(f"supplier_catalog.csv: read={raw_supp_cnt}, valid={len(valid_suppliers)}, rejected={sum(supp_rej.values())}")
    for k, v in supp_corr.items():
        print(f"  [corrected] {k}: {v}")
    for k, v in supp_rej.items():
        print(f"  [rejected]  {k}: {v}")

    print("\n=== Upserted Table Counts (Parent -> Child Order) ===")
    print(f"  1. categories:        {n_cat}")
    print(f"  2. customers:         {n_cust}")
    print(f"  3. suppliers:         {n_supp}")
    print(f"  4. products:          {n_prod}")
    print(f"  5. product_suppliers: {n_ps}")
    print(f"  6. orders:            {n_ord}")
    print(f"  7. order_items:       {n_oi}")


if __name__ == "__main__":
    main()
