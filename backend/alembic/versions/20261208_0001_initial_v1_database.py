"""Create AMS V1 database foundation

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA core")
    op.execute("CREATE SCHEMA catalog")
    op.execute("CREATE SCHEMA inventory")
    op.execute("CREATE SCHEMA system")

    op.execute("""
    CREATE TABLE core.organizations (
        id uuid PRIMARY KEY,
        name text NOT NULL CHECK (btrim(name) <> ''),
        legal_name text,
        registration_number text,
        tax_identifier text,
        address text,
        phone text,
        email text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now()
    )
    """)
    op.execute("""
    CREATE TABLE core.shops (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        name text NOT NULL CHECK (btrim(name) <> ''),
        code text NOT NULL CHECK (btrim(code) <> ''),
        address text,
        phone text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id)
    )
    """)
    op.execute("CREATE UNIQUE INDEX uq_shops_org_code ON core.shops (organization_id, lower(code))")

    op.execute("""
    CREATE TABLE core.users (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        username text NOT NULL CHECK (btrim(username) <> ''),
        email text,
        password_hash text NOT NULL,
        full_name text NOT NULL CHECK (btrim(full_name) <> ''),
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        last_login_at timestamptz,
        UNIQUE (organization_id, id)
    )
    """)
    op.execute("CREATE UNIQUE INDEX uq_users_org_username ON core.users (organization_id, lower(username))")
    op.execute("""
    CREATE UNIQUE INDEX uq_users_org_email ON core.users (organization_id, lower(email))
    WHERE email IS NOT NULL
    """)

    op.execute("""
    CREATE TABLE core.roles (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        name text NOT NULL CHECK (btrim(name) <> ''),
        description text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id)
    )
    """)
    op.execute("CREATE UNIQUE INDEX uq_roles_org_name ON core.roles (organization_id, lower(name))")

    op.execute("""
    CREATE TABLE core.permissions (
        id uuid PRIMARY KEY,
        code text NOT NULL UNIQUE CHECK (btrim(code) <> ''),
        description text NOT NULL
    )
    """)
    op.execute("""
    CREATE TABLE core.role_permissions (
        role_id uuid NOT NULL REFERENCES core.roles(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        permission_id uuid NOT NULL REFERENCES core.permissions(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        PRIMARY KEY (role_id, permission_id)
    )
    """)
    op.execute("""
    CREATE TABLE core.user_shop_roles (
        organization_id uuid NOT NULL,
        user_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        role_id uuid NOT NULL,
        assigned_by uuid NOT NULL,
        assigned_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (organization_id, user_id, shop_id, role_id),
        FOREIGN KEY (organization_id, user_id) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id) REFERENCES core.shops(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, role_id) REFERENCES core.roles(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, assigned_by) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)

    op.execute("""
    CREATE TABLE catalog.units (
        id uuid PRIMARY KEY,
        code text NOT NULL UNIQUE CHECK (btrim(code) <> ''),
        name text NOT NULL CHECK (btrim(name) <> ''),
        decimal_places smallint NOT NULL CHECK (decimal_places BETWEEN 0 AND 3),
        is_active boolean NOT NULL DEFAULT true
    )
    """)
    op.execute("""
    CREATE TABLE catalog.brands (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        name text NOT NULL CHECK (btrim(name) <> ''),
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id)
    )
    """)
    op.execute("CREATE UNIQUE INDEX uq_brands_org_name ON catalog.brands (organization_id, lower(name))")

    op.execute("""
    CREATE TABLE catalog.categories (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        parent_category_id uuid,
        name text NOT NULL CHECK (btrim(name) <> ''),
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id),
        FOREIGN KEY (organization_id, parent_category_id)
            REFERENCES catalog.categories(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)
    op.execute("CREATE INDEX ix_categories_org_parent ON catalog.categories (organization_id, parent_category_id)")

    op.execute("""
    CREATE TABLE catalog.products (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        internal_reference text NOT NULL CHECK (btrim(internal_reference) <> ''),
        designation text NOT NULL CHECK (btrim(designation) <> ''),
        brand_id uuid,
        category_id uuid,
        unit_id uuid NOT NULL REFERENCES catalog.units(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        description text,
        minimum_stock numeric(18,3) CHECK (minimum_stock IS NULL OR minimum_stock >= 0),
        notes text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id),
        FOREIGN KEY (organization_id, brand_id) REFERENCES catalog.brands(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, category_id) REFERENCES catalog.categories(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)
    op.execute("CREATE UNIQUE INDEX uq_products_org_reference ON catalog.products (organization_id, lower(internal_reference))")
    op.execute("CREATE INDEX ix_products_org_designation ON catalog.products (organization_id, lower(designation))")
    op.execute("CREATE INDEX ix_products_org_brand ON catalog.products (organization_id, brand_id)")
    op.execute("CREATE INDEX ix_products_org_category ON catalog.products (organization_id, category_id)")

    op.execute("""
    CREATE TABLE catalog.product_identifiers (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        product_id uuid NOT NULL,
        identifier_type text NOT NULL CHECK (identifier_type IN ('manufacturer','oem','aftermarket','barcode','supplier')),
        identifier_value text NOT NULL CHECK (btrim(identifier_value) <> ''),
        source_brand_id uuid,
        is_primary boolean NOT NULL DEFAULT false,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (organization_id, product_id) REFERENCES catalog.products(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, source_brand_id) REFERENCES catalog.brands(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_product_identifier_no_source
    ON catalog.product_identifiers (organization_id, identifier_type, lower(btrim(identifier_value)))
    WHERE source_brand_id IS NULL
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_product_identifier_with_source
    ON catalog.product_identifiers (
        organization_id, identifier_type, source_brand_id, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NOT NULL
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_product_primary_identifier
    ON catalog.product_identifiers (organization_id, product_id, identifier_type)
    WHERE is_primary
    """)
    op.execute("CREATE INDEX ix_product_identifiers_product ON catalog.product_identifiers (product_id)")

    op.execute("""
    CREATE TABLE inventory.storage_locations (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        parent_location_id uuid,
        location_code text NOT NULL CHECK (btrim(location_code) <> ''),
        name text NOT NULL CHECK (btrim(name) <> ''),
        location_type text NOT NULL CHECK (location_type IN ('area','shelf','bin','other')),
        description text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, shop_id, id),
        FOREIGN KEY (organization_id, shop_id) REFERENCES core.shops(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, parent_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)
    op.execute("CREATE UNIQUE INDEX uq_locations_shop_code ON inventory.storage_locations (shop_id, lower(location_code))")
    op.execute("CREATE INDEX ix_locations_shop_parent ON inventory.storage_locations (shop_id, parent_location_id)")

    op.execute("""
    CREATE TABLE inventory.stock_balances (
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        product_id uuid NOT NULL,
        storage_location_id uuid NOT NULL,
        quantity numeric(18,3) NOT NULL DEFAULT 0 CHECK (quantity >= 0),
        updated_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (shop_id, product_id, storage_location_id),
        FOREIGN KEY (organization_id, shop_id) REFERENCES core.shops(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, product_id) REFERENCES catalog.products(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, storage_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)
    op.execute("CREATE INDEX ix_stock_balances_shop_product ON inventory.stock_balances (shop_id, product_id)")

    op.execute("""
    CREATE TABLE inventory.inventory_transactions (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        transaction_type text NOT NULL CHECK (
            transaction_type IN ('initial_stock','receipt','issue','adjustment','transfer','reversal')
        ),
        status text NOT NULL CHECK (status IN ('draft','posted','voided')),
        reference_number text,
        reason text,
        created_by uuid NOT NULL,
        posted_by uuid,
        transaction_date timestamptz NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        posted_at timestamptz,
        reversal_of_transaction_id uuid,
        UNIQUE (organization_id, shop_id, id),
        FOREIGN KEY (organization_id, shop_id) REFERENCES core.shops(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, created_by) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, posted_by) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        CHECK (
            (status = 'posted' AND posted_at IS NOT NULL AND posted_by IS NOT NULL)
            OR (status <> 'posted' AND posted_at IS NULL)
        )
    )
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_transactions_shop_reference
    ON inventory.inventory_transactions (shop_id, lower(reference_number))
    WHERE reference_number IS NOT NULL
    """)
    op.execute("CREATE INDEX ix_transactions_shop_date ON inventory.inventory_transactions (shop_id, transaction_date DESC, id)")

    op.execute("""
    CREATE TABLE inventory.inventory_transaction_lines (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        transaction_id uuid NOT NULL,
        line_number integer NOT NULL CHECK (line_number > 0),
        product_id uuid NOT NULL,
        source_location_id uuid,
        destination_location_id uuid,
        quantity numeric(18,3) NOT NULL CHECK (quantity > 0),
        unit_id uuid NOT NULL REFERENCES catalog.units(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        notes text,
        UNIQUE (transaction_id, line_number),
        FOREIGN KEY (organization_id, shop_id, transaction_id)
            REFERENCES inventory.inventory_transactions(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, product_id)
            REFERENCES catalog.products(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, source_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, destination_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        CHECK (source_location_id IS NOT NULL OR destination_location_id IS NOT NULL),
        CHECK (source_location_id IS DISTINCT FROM destination_location_id)
    )
    """)
    op.execute("CREATE INDEX ix_transaction_lines_product ON inventory.inventory_transaction_lines (product_id, transaction_id)")
    op.execute("CREATE INDEX ix_transaction_lines_source ON inventory.inventory_transaction_lines (source_location_id)")
    op.execute("CREATE INDEX ix_transaction_lines_destination ON inventory.inventory_transaction_lines (destination_location_id)")

    op.execute("""
    CREATE TABLE inventory.stocktaking_sessions (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        status text NOT NULL CHECK (status IN ('in_progress','posted','cancelled')),
        started_by uuid NOT NULL,
        completed_by uuid,
        started_at timestamptz NOT NULL DEFAULT now(),
        completed_at timestamptz,
        notes text,
        adjustment_transaction_id uuid,
        UNIQUE (organization_id, shop_id, id),
        FOREIGN KEY (organization_id, shop_id) REFERENCES core.shops(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, started_by) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, completed_by) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        CHECK (
            (status = 'posted' AND completed_at IS NOT NULL AND completed_by IS NOT NULL
             AND adjustment_transaction_id IS NOT NULL)
            OR (status <> 'posted')
        )
    )
    """)
    op.execute("CREATE INDEX ix_stocktaking_shop_started ON inventory.stocktaking_sessions (shop_id, started_at DESC)")

    op.execute("""
    CREATE TABLE inventory.stocktaking_items (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        session_id uuid NOT NULL,
        product_id uuid NOT NULL,
        storage_location_id uuid NOT NULL,
        expected_quantity numeric(18,3) NOT NULL,
        counted_quantity numeric(18,3) CHECK (counted_quantity IS NULL OR counted_quantity >= 0),
        discrepancy numeric(18,3),
        notes text,
        UNIQUE (session_id, product_id, storage_location_id),
        FOREIGN KEY (organization_id, shop_id, session_id)
            REFERENCES inventory.stocktaking_sessions(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, product_id)
            REFERENCES catalog.products(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, storage_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        CHECK (discrepancy IS NULL OR discrepancy = counted_quantity - expected_quantity)
    )
    """)
    op.execute("CREATE INDEX ix_stocktaking_items_product_location ON inventory.stocktaking_items (product_id, storage_location_id)")

    op.execute("""
    CREATE TABLE system.audit_logs (
        id uuid PRIMARY KEY,
        organization_id uuid,
        shop_id uuid,
        user_id uuid,
        action text NOT NULL,
        entity_type text NOT NULL,
        entity_id uuid,
        occurred_at timestamptz NOT NULL DEFAULT now(),
        details jsonb NOT NULL DEFAULT '{}'::jsonb
    )
    """)
    op.execute("CREATE INDEX ix_audit_org_occurred ON system.audit_logs (organization_id, occurred_at DESC)")
    op.execute("CREATE INDEX ix_audit_shop_occurred ON system.audit_logs (shop_id, occurred_at DESC)")

    op.execute("""
    CREATE TABLE system.system_settings (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON UPDATE RESTRICT ON DELETE RESTRICT,
        shop_id uuid,
        setting_key text NOT NULL CHECK (btrim(setting_key) <> ''),
        setting_value jsonb NOT NULL,
        updated_by uuid NOT NULL,
        updated_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (organization_id, shop_id) REFERENCES core.shops(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, updated_by) REFERENCES core.users(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_system_org_setting
    ON system.system_settings (organization_id, setting_key)
    WHERE shop_id IS NULL
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_system_shop_setting
    ON system.system_settings (organization_id, shop_id, setting_key)
    WHERE shop_id IS NOT NULL
    """)

    op.execute("""
    INSERT INTO catalog.units (id, code, name, decimal_places, is_active)
    VALUES
      ('00000000-0000-0000-0000-000000000001', 'piece', 'Piece', 0, true),
      ('00000000-0000-0000-0000-000000000002', 'litre', 'Litre', 3, true),
      ('00000000-0000-0000-0000-000000000003', 'kilogram', 'Kilogram', 3, true),
      ('00000000-0000-0000-0000-000000000004', 'metre', 'Metre', 3, true),
      ('00000000-0000-0000-0000-000000000005', 'box', 'Box', 0, true)
    """)


def downgrade() -> None:
    op.execute("DROP SCHEMA system CASCADE")
    op.execute("DROP SCHEMA inventory CASCADE")
    op.execute("DROP SCHEMA catalog CASCADE")
    op.execute("DROP SCHEMA core CASCADE")
