"""Add phase-four commerce, pricing, and import foundations.

Revision ID: 0002_phase4
Revises: 0001_initial
"""

from alembic import op

revision = "0002_phase4"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("catalog.brand.write", "Manage product brands"),
    ("catalog.category.write", "Manage product categories"),
    ("catalog.identifier.write", "Manage product identifiers"),
    ("catalog.import.write", "Import catalog products"),
    ("commerce.parties.read", "View customers and suppliers"),
    ("commerce.parties.write", "Manage customers and suppliers"),
    ("commerce.documents.read", "View business documents"),
    ("commerce.documents.write", "Create and manage business documents"),
    ("commerce.payments.write", "Record and reverse payments"),
    ("inventory.stocktaking.read", "View stocktakes"),
    ("inventory.stocktaking.write", "Manage and post stocktakes"),
    ("system.audit.read", "View the audit log"),
)


def upgrade() -> None:
    op.execute("ALTER TABLE catalog.products ADD COLUMN purchase_price numeric(18,3)")
    op.execute("ALTER TABLE catalog.products ADD COLUMN sale_price numeric(18,3)")

    op.execute("""
    CREATE TABLE catalog.catalog_import_jobs (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        source_filename text NOT NULL,
        import_type text NOT NULL CHECK (import_type IN ('products')),
        status text NOT NULL CHECK (status IN ('completed')),
        row_count integer NOT NULL CHECK (row_count >= 0),
        imported_count integer NOT NULL CHECK (imported_count >= 0),
        error_count integer NOT NULL DEFAULT 0 CHECK (error_count >= 0),
        created_by uuid NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (organization_id, shop_id)
            REFERENCES core.shops(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, created_by)
            REFERENCES core.users(organization_id, id) ON DELETE RESTRICT
    )
    """)
    op.execute(
        "CREATE INDEX ix_catalog_import_jobs_shop_date "
        "ON catalog.catalog_import_jobs (shop_id, created_at DESC)"
    )

    op.execute("CREATE SCHEMA commerce")
    op.execute("""
    CREATE TABLE commerce.third_parties (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id) ON DELETE RESTRICT,
        party_type text NOT NULL CHECK (party_type IN ('customer', 'supplier', 'both')),
        display_name text NOT NULL CHECK (btrim(display_name) <> ''),
        legal_name text,
        tax_identifier text,
        phone text,
        email text,
        address text,
        notes text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id)
    )
    """)
    op.execute(
        "CREATE UNIQUE INDEX uq_third_parties_org_tax_identifier "
        "ON commerce.third_parties (organization_id, lower(btrim(tax_identifier))) "
        "WHERE tax_identifier IS NOT NULL AND btrim(tax_identifier) <> ''"
    )
    op.execute(
        "CREATE INDEX ix_third_parties_org_name "
        "ON commerce.third_parties (organization_id, lower(display_name))"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_categories_org_root_name "
        "ON catalog.categories (organization_id, lower(btrim(name))) "
        "WHERE parent_category_id IS NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_categories_org_parent_name "
        "ON catalog.categories (organization_id, parent_category_id, lower(btrim(name))) "
        "WHERE parent_category_id IS NOT NULL"
    )

    op.execute("""
    CREATE TABLE commerce.business_documents (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        document_type text NOT NULL CHECK (document_type IN ('sale', 'purchase')),
        status text NOT NULL CHECK (status IN ('draft', 'validated', 'cancelled')),
        document_number text,
        third_party_id uuid,
        currency text NOT NULL DEFAULT 'TND',
        tax_regime text,
        reference_number text,
        document_date timestamptz NOT NULL,
        subtotal numeric(18,3) NOT NULL DEFAULT 0 CHECK (subtotal >= 0),
        discount_percent numeric(7,4) NOT NULL DEFAULT 0
            CHECK (discount_percent >= 0 AND discount_percent <= 100),
        discount_amount numeric(18,3) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
        tax_amount numeric(18,3) NOT NULL DEFAULT 0 CHECK (tax_amount >= 0),
        stamp_amount numeric(18,3) NOT NULL DEFAULT 0 CHECK (stamp_amount >= 0),
        total_amount numeric(18,3) NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
        created_by uuid NOT NULL,
        validated_by uuid,
        validated_at timestamptz,
        cancelled_by uuid,
        cancelled_at timestamptz,
        cancellation_reason text,
        inventory_transaction_id uuid,
        reversal_transaction_id uuid,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, shop_id, id),
        UNIQUE (shop_id, document_number),
        FOREIGN KEY (organization_id, shop_id)
            REFERENCES core.shops(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, third_party_id)
            REFERENCES commerce.third_parties(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, created_by)
            REFERENCES core.users(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, validated_by)
            REFERENCES core.users(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, cancelled_by)
            REFERENCES core.users(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, inventory_transaction_id)
            REFERENCES inventory.inventory_transactions(organization_id, shop_id, id)
            ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, reversal_transaction_id)
            REFERENCES inventory.inventory_transactions(organization_id, shop_id, id)
            ON DELETE RESTRICT,
        CHECK ((status = 'draft' AND document_number IS NULL AND validated_at IS NULL)
            OR (status <> 'draft' AND document_number IS NOT NULL AND validated_at IS NOT NULL)),
        CHECK ((status = 'cancelled' AND cancelled_at IS NOT NULL
            AND cancelled_by IS NOT NULL AND cancellation_reason IS NOT NULL)
            OR (status <> 'cancelled' AND cancelled_at IS NULL))
    )
    """)
    op.execute(
        "CREATE INDEX ix_business_documents_shop_date "
        "ON commerce.business_documents (shop_id, document_date DESC)"
    )
    op.execute(
        "CREATE INDEX ix_business_documents_party_date "
        "ON commerce.business_documents (third_party_id, document_date DESC)"
    )

    op.execute("""
    CREATE TABLE commerce.business_document_lines (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        document_id uuid NOT NULL,
        line_number integer NOT NULL CHECK (line_number > 0),
        product_id uuid NOT NULL,
        product_reference text NOT NULL,
        product_designation text NOT NULL,
        unit_id uuid NOT NULL REFERENCES catalog.units(id) ON DELETE RESTRICT,
        quantity numeric(18,3) NOT NULL CHECK (quantity > 0),
        unit_price numeric(18,3) NOT NULL CHECK (unit_price >= 0),
        tax_rate numeric(7,4) NOT NULL DEFAULT 0 CHECK (tax_rate >= 0 AND tax_rate <= 100),
        source_location_id uuid,
        destination_location_id uuid,
        net_amount numeric(18,3) NOT NULL CHECK (net_amount >= 0),
        discount_amount numeric(18,3) NOT NULL CHECK (discount_amount >= 0),
        taxable_amount numeric(18,3) NOT NULL CHECK (taxable_amount >= 0),
        tax_amount numeric(18,3) NOT NULL CHECK (tax_amount >= 0),
        total_amount numeric(18,3) NOT NULL CHECK (total_amount >= 0),
        UNIQUE (document_id, line_number),
        FOREIGN KEY (organization_id, shop_id, document_id)
            REFERENCES commerce.business_documents(organization_id, shop_id, id)
            ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, product_id)
            REFERENCES catalog.products(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, source_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, shop_id, destination_location_id)
            REFERENCES inventory.storage_locations(organization_id, shop_id, id)
            ON DELETE RESTRICT,
        CHECK ((source_location_id IS NULL) <> (destination_location_id IS NULL))
    )
    """)
    op.execute(
        "CREATE INDEX ix_business_document_lines_product "
        "ON commerce.business_document_lines (organization_id, product_id)"
    )

    op.execute("""
    CREATE TABLE commerce.document_sequences (
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        document_type text NOT NULL CHECK (document_type IN ('sale', 'purchase')),
        calendar_year integer NOT NULL CHECK (calendar_year BETWEEN 2000 AND 2200),
        next_number integer NOT NULL CHECK (next_number > 0),
        PRIMARY KEY (organization_id, shop_id, document_type, calendar_year),
        FOREIGN KEY (organization_id, shop_id)
            REFERENCES core.shops(organization_id, id) ON DELETE RESTRICT
    )
    """)

    op.execute("""
    CREATE TABLE commerce.payments (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        shop_id uuid NOT NULL,
        document_id uuid NOT NULL,
        amount numeric(18,3) NOT NULL CHECK (amount > 0),
        payment_method text NOT NULL
            CHECK (payment_method IN ('cash', 'card', 'bank_transfer', 'cheque', 'other')),
        reference_number text,
        payment_date timestamptz NOT NULL,
        status text NOT NULL CHECK (status IN ('posted', 'reversed')),
        created_by uuid NOT NULL,
        reversed_by uuid,
        reversed_at timestamptz,
        reversal_reason text,
        created_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (organization_id, shop_id, document_id)
            REFERENCES commerce.business_documents(organization_id, shop_id, id)
            ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, created_by)
            REFERENCES core.users(organization_id, id) ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, reversed_by)
            REFERENCES core.users(organization_id, id) ON DELETE RESTRICT,
        CHECK ((status = 'posted' AND reversed_at IS NULL AND reversed_by IS NULL)
            OR (status = 'reversed' AND reversed_at IS NOT NULL AND reversed_by IS NOT NULL
                AND reversal_reason IS NOT NULL))
    )
    """)
    op.execute(
        "CREATE INDEX ix_payments_document_date "
        "ON commerce.payments (document_id, payment_date DESC)"
    )

    permission_values = ", ".join(
        f"('{code}', '{description.replace(chr(39), chr(39) * 2)}')"
        for code, description in PERMISSIONS
    )
    op.execute(
        "INSERT INTO core.permissions (id, code, description) "
        f"SELECT gen_random_uuid(), new.code, new.description FROM (VALUES {permission_values}) "
        "AS new(code, description)"
    )
    op.execute("""
    INSERT INTO core.role_permissions (role_id, permission_id)
    SELECT role.id, permission.id
    FROM core.roles AS role
    CROSS JOIN core.permissions AS permission
    WHERE lower(role.name) = 'administrator' AND permission.code IN (
        'catalog.brand.write', 'catalog.category.write', 'catalog.identifier.write',
        'catalog.import.write', 'commerce.parties.read', 'commerce.parties.write',
        'commerce.documents.read', 'commerce.documents.write', 'commerce.payments.write',
        'inventory.stocktaking.read', 'inventory.stocktaking.write', 'system.audit.read'
    )
    ON CONFLICT DO NOTHING
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM core.role_permissions
    WHERE permission_id IN (
        SELECT id FROM core.permissions WHERE code IN (
            'catalog.brand.write', 'catalog.category.write', 'catalog.identifier.write',
            'catalog.import.write', 'commerce.parties.read', 'commerce.parties.write',
            'commerce.documents.read', 'commerce.documents.write', 'commerce.payments.write',
            'inventory.stocktaking.read', 'inventory.stocktaking.write', 'system.audit.read'
        )
    )
    """)
    op.execute("""
    DELETE FROM core.permissions
    WHERE code IN (
        'catalog.brand.write', 'catalog.category.write', 'catalog.identifier.write',
        'catalog.import.write', 'commerce.parties.read', 'commerce.parties.write',
        'commerce.documents.read', 'commerce.documents.write', 'commerce.payments.write',
        'inventory.stocktaking.read', 'inventory.stocktaking.write', 'system.audit.read'
    )
    """)
    op.execute("DROP TABLE commerce.payments")
    op.execute("DROP TABLE commerce.document_sequences")
    op.execute("DROP TABLE commerce.business_document_lines")
    op.execute("DROP TABLE commerce.business_documents")
    op.execute("DROP TABLE commerce.third_parties")
    op.execute("DROP SCHEMA commerce")
    op.execute("DROP TABLE catalog.catalog_import_jobs")
    op.execute("DROP INDEX catalog.uq_categories_org_parent_name")
    op.execute("DROP INDEX catalog.uq_categories_org_root_name")
    op.execute("ALTER TABLE catalog.products DROP COLUMN sale_price")
    op.execute("ALTER TABLE catalog.products DROP COLUMN purchase_price")
