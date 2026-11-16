-- Phase 1 Source Schema: Retail Order and Supplier Management
-- Target DBMS: PostgreSQL

CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    -- Exception: full_name and city are not UNIQUE because multiple customers can share names or cities.
    city VARCHAR(80) NOT NULL,
    state CHAR(2) NOT NULL CHECK (char_length(trim(state)) = 2),
    created_at DATE NOT NULL
);

CREATE TABLE suppliers (
    supplier_id INTEGER PRIMARY KEY,
    -- Exception: supplier_name is not UNIQUE to allow distinct regional divisions with separate contact emails.
    supplier_name VARCHAR(150) NOT NULL,
    contact_email VARCHAR(255) NOT NULL UNIQUE,
    country VARCHAR(80) NOT NULL
);

CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    sku VARCHAR(32) NOT NULL UNIQUE,
    product_name VARCHAR(150) NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(category_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price > 0),
    discontinued BOOLEAN NOT NULL DEFAULT FALSE
);

-- Resolves M:N relationship between products and suppliers
CREATE TABLE product_suppliers (
    product_id INTEGER NOT NULL REFERENCES products(product_id) ON UPDATE CASCADE ON DELETE CASCADE,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(supplier_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    supply_cost NUMERIC(10, 2) NOT NULL CHECK (supply_cost > 0),
    lead_time_days INTEGER NOT NULL CHECK (lead_time_days >= 1),
    PRIMARY KEY (product_id, supplier_id)
);

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    order_date DATE NOT NULL,
    -- Exception to NOT NULL: orders that are pending, paid, or cancelled have not shipped yet.
    shipped_date DATE NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('pending', 'paid', 'shipped', 'cancelled')),
    CONSTRAINT chk_orders_ship_consistency CHECK (
        (status = 'shipped' AND shipped_date IS NOT NULL AND shipped_date >= order_date)
        OR (status <> 'shipped' AND shipped_date IS NULL)
    )
);

-- Resolves M:N relationship between orders and products
CREATE TABLE order_items (
    order_id INTEGER NOT NULL REFERENCES orders(order_id) ON UPDATE CASCADE ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(product_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    -- Historical transaction price at order time; kept separate from products.unit_price.
    unit_price NUMERIC(10, 2) NOT NULL CHECK (unit_price > 0),
    discount_pct NUMERIC(5, 2) NOT NULL DEFAULT 0.00 CHECK (discount_pct >= 0 AND discount_pct <= 100),
    PRIMARY KEY (order_id, product_id)
);

CREATE INDEX idx_products_category_id ON products(category_id);
CREATE INDEX idx_orders_customer_id ON orders(customer_id);
CREATE INDEX idx_order_items_product_id ON order_items(product_id);
CREATE INDEX idx_product_suppliers_supplier_id ON product_suppliers(supplier_id);
