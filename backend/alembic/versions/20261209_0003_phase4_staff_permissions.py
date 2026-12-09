"""Scope Phase 4 permissions to administrator and staff roles.

Revision ID: 0003_phase4_staff_permissions
Revises: 0002_phase4
"""

from alembic import op

revision = "0003_phase4_staff_permissions"
down_revision = "0002_phase4"
branch_labels = None
depends_on = None


PERMISSION_CODES = (
    "catalog.brand.write",
    "catalog.category.write",
    "catalog.identifier.write",
    "catalog.import.write",
    "commerce.parties.read",
    "commerce.parties.write",
    "commerce.documents.read",
    "commerce.documents.write",
    "commerce.payments.write",
    "inventory.stocktaking.read",
    "inventory.stocktaking.write",
    "system.audit.read",
)


def upgrade() -> None:
    codes = ", ".join(f"'{code}'" for code in PERMISSION_CODES)
    op.execute(f"""
    DELETE FROM core.role_permissions AS assignment
    USING core.roles AS role, core.permissions AS permission
    WHERE assignment.role_id = role.id
      AND assignment.permission_id = permission.id
      AND permission.code IN ({codes})
      AND (
          lower(role.name) NOT IN ('administrator', 'staff')
          OR (lower(role.name) = 'staff' AND permission.code = 'system.audit.read')
      )
    """)
    op.execute(f"""
    INSERT INTO core.role_permissions (role_id, permission_id)
    SELECT role.id, permission.id
    FROM core.roles AS role
    CROSS JOIN core.permissions AS permission
    WHERE permission.code IN ({codes})
      AND (
          lower(role.name) = 'administrator'
          OR (lower(role.name) = 'staff' AND permission.code <> 'system.audit.read')
      )
    ON CONFLICT DO NOTHING
    """)


def downgrade() -> None:
    pass
