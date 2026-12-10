"""Add reusable vehicle specifications and product fitments.

Revision ID: 0007_vehicle_fitments
Revises: 0006_tax_and_settlement
"""

from alembic import op

revision = "0007_vehicle_fitments"
down_revision = "0006_tax_and_settlement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX catalog.uq_product_identifier_no_source")
    op.execute("DROP INDEX catalog.uq_product_identifier_with_source")
    op.execute("""
    CREATE UNIQUE INDEX uq_product_identifier_no_source
    ON catalog.product_identifiers (
        organization_id, identifier_type, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NULL AND identifier_type <> 'oem'
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_product_identifier_with_source
    ON catalog.product_identifiers (
        organization_id, identifier_type, source_brand_id, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NOT NULL AND identifier_type <> 'oem'
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_oem_product_identifier_no_source
    ON catalog.product_identifiers (
        organization_id, product_id, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NULL AND identifier_type = 'oem'
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_oem_product_identifier_with_source
    ON catalog.product_identifiers (
        organization_id, product_id, source_brand_id, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NOT NULL AND identifier_type = 'oem'
    """)

    op.execute("""
    CREATE TABLE catalog.vehicles (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL REFERENCES core.organizations(id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        make varchar(100) NOT NULL CHECK (btrim(make) <> ''),
        model varchar(120) NOT NULL CHECK (btrim(model) <> ''),
        generation varchar(100),
        model_code varchar(100),
        body_code varchar(100),
        trim varchar(120),
        engine_code varchar(120),
        engine_description varchar(200),
        engine_displacement_cc numeric(8,1)
            CHECK (engine_displacement_cc IS NULL OR engine_displacement_cc > 0),
        fuel_type varchar(50),
        power_kw numeric(8,2) CHECK (power_kw IS NULL OR power_kw > 0),
        production_start_year smallint,
        production_end_year smallint,
        notes text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        UNIQUE (organization_id, id),
        CHECK (
            production_start_year IS NULL OR production_start_year BETWEEN 1886 AND 2200
        ),
        CHECK (
            production_end_year IS NULL OR production_end_year BETWEEN 1886 AND 2200
        ),
        CHECK (
            production_end_year IS NULL OR production_start_year IS NULL
            OR production_end_year >= production_start_year
        )
    )
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_vehicles_org_identity
    ON catalog.vehicles (
        organization_id,
        lower(btrim(make)),
        lower(btrim(model)),
        lower(btrim(coalesce(generation, ''))),
        lower(btrim(coalesce(model_code, ''))),
        lower(btrim(coalesce(body_code, ''))),
        lower(btrim(coalesce(trim, ''))),
        lower(btrim(coalesce(engine_code, ''))),
        lower(btrim(coalesce(fuel_type, ''))),
        coalesce(engine_displacement_cc, 0),
        coalesce(power_kw, 0)
    )
    """)
    op.execute("""
    CREATE INDEX ix_vehicles_org_make_model
    ON catalog.vehicles (organization_id, lower(make), lower(model))
    """)
    op.execute("""
    CREATE TABLE catalog.product_vehicle_fitments (
        id uuid PRIMARY KEY,
        organization_id uuid NOT NULL,
        product_id uuid NOT NULL,
        vehicle_id uuid NOT NULL,
        start_year smallint,
        end_year smallint,
        source_name varchar(160),
        source_application varchar(1000),
        notes text,
        is_active boolean NOT NULL DEFAULT true,
        created_at timestamptz NOT NULL DEFAULT now(),
        updated_at timestamptz NOT NULL DEFAULT now(),
        FOREIGN KEY (organization_id, product_id)
            REFERENCES catalog.products(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY (organization_id, vehicle_id)
            REFERENCES catalog.vehicles(organization_id, id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        UNIQUE (organization_id, product_id, vehicle_id),
        CHECK (start_year IS NULL OR start_year BETWEEN 1886 AND 2200),
        CHECK (end_year IS NULL OR end_year BETWEEN 1886 AND 2200),
        CHECK (end_year IS NULL OR start_year IS NULL OR end_year >= start_year)
    )
    """)
    op.execute("""
    CREATE INDEX ix_fitments_org_product_active
    ON catalog.product_vehicle_fitments (organization_id, product_id, is_active)
    """)
    op.execute("""
    CREATE INDEX ix_fitments_org_vehicle_active
    ON catalog.product_vehicle_fitments (organization_id, vehicle_id, is_active)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE catalog.product_vehicle_fitments")
    op.execute("DROP TABLE catalog.vehicles")
    op.execute("DROP INDEX catalog.uq_oem_product_identifier_with_source")
    op.execute("DROP INDEX catalog.uq_oem_product_identifier_no_source")
    op.execute("DROP INDEX catalog.uq_product_identifier_with_source")
    op.execute("DROP INDEX catalog.uq_product_identifier_no_source")
    op.execute("""
    CREATE UNIQUE INDEX uq_product_identifier_no_source
    ON catalog.product_identifiers (
        organization_id, identifier_type, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NULL
    """)
    op.execute("""
    CREATE UNIQUE INDEX uq_product_identifier_with_source
    ON catalog.product_identifiers (
        organization_id, identifier_type, source_brand_id, lower(btrim(identifier_value))
    )
    WHERE source_brand_id IS NOT NULL
    """)
