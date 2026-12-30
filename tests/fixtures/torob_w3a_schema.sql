-- Disposable fixture only: relevant column types/constraints from
-- app/db/models/product.py and base.py at cc4b46f5; NOT a restored schema.
CREATE TABLE categories (
    id integer PRIMARY KEY,
    name varchar(100) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE products (
    id integer PRIMARY KEY,
    sku varchar(50) NOT NULL,
    slug varchar(255) NOT NULL UNIQUE,
    name varchar(255) NOT NULL,
    category_id integer NOT NULL REFERENCES categories(id),
    base_price numeric(15,2),
    original_price numeric(15,2),
    is_available boolean NOT NULL DEFAULT true,
    is_active boolean NOT NULL DEFAULT true,
    deleted_at timestamptz,
    warranty_text varchar(255),
    short_description text,
    description text,
    specifications jsonb NOT NULL DEFAULT '{}'::jsonb,
    stock_quantity numeric(12,2) NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_products_category_id ON products(category_id);
CREATE UNIQUE INDEX uq_products_sku_active ON products(sku) WHERE deleted_at IS NULL;

CREATE TABLE product_images (
    id integer PRIMARY KEY,
    product_id integer NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    image_url varchar(500) NOT NULL,
    image_role varchar(32) NOT NULL DEFAULT 'legacy_unknown'
        CHECK (image_role IN ('legacy_unknown','exact_model','family_representative')),
    is_primary boolean NOT NULL DEFAULT false,
    display_order integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_product_images_one_primary ON product_images(product_id) WHERE is_primary IS TRUE;
