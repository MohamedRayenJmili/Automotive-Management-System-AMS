from uuid import uuid4

from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    Organization,
    Permission,
    Role,
    RolePermission,
    Shop,
    Unit,
    User,
    UserShopRole,
)

DEFAULT_UNITS = (
    ("piece", "Piece", 0),
    ("litre", "Litre", 3),
    ("kilogram", "Kilogram", 3),
    ("metre", "Metre", 3),
    ("box", "Box", 0),
)

OWNER_PERMISSIONS = (
    ("catalog.product.read", "View products"),
    ("catalog.product.write", "Create and update products"),
    ("inventory.location.read", "View storage locations"),
    ("inventory.location.write", "Manage storage locations"),
    ("inventory.balance.read", "View stock balances"),
    ("inventory.transaction.post", "Post inventory movements"),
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


def bootstrap_database() -> None:
    if not settings.bootstrap_admin_password:
        return
    if not settings.secret_key or len(settings.secret_key) < 32:
        raise RuntimeError("Set AMS_SECRET_KEY to at least 32 characters before bootstrapping.")
    if len(settings.bootstrap_admin_password) < 11:
        raise RuntimeError("AMS_BOOTSTRAP_ADMIN_PASSWORD must contain at least 11 characters.")
    if not settings.bootstrap_admin_username.strip():
        raise RuntimeError("AMS_BOOTSTRAP_ADMIN_USERNAME must not be blank.")

    with SessionLocal.begin() as session:
        existing_user = session.scalar(select(User.id).limit(1))
        if existing_user is not None:
            return

        organization = session.scalar(select(Organization).limit(1))
        if organization is None:
            organization = Organization(id=uuid4(), name=settings.bootstrap_organization_name)
            session.add(organization)
            session.flush()

        shop = session.scalar(select(Shop).where(Shop.organization_id == organization.id).limit(1))
        if shop is None:
            shop = Shop(
                id=uuid4(),
                organization_id=organization.id,
                name=settings.bootstrap_shop_name,
                code=settings.bootstrap_shop_code,
            )
            session.add(shop)

        user = User(
            id=uuid4(),
            organization_id=organization.id,
            username=settings.bootstrap_admin_username.strip(),
            password_hash=hash_password(settings.bootstrap_admin_password),
            full_name="AMS Administrator",
            is_active=True,
        )
        role = Role(
            id=uuid4(),
            organization_id=organization.id,
            name="Administrator",
            description="Local prototype administrator",
        )
        session.add_all((user, role))
        session.flush()
        session.add(
            UserShopRole(
                organization_id=organization.id,
                user_id=user.id,
                shop_id=shop.id,
                role_id=role.id,
                assigned_by=user.id,
            )
        )

        for unit_code, unit_name, decimal_places in DEFAULT_UNITS:
            unit = session.scalar(select(Unit).where(Unit.code == unit_code))
            if unit is None:
                session.add(
                    Unit(
                        id=uuid4(),
                        code=unit_code,
                        name=unit_name,
                        decimal_places=decimal_places,
                        is_active=True,
                    )
                )

        for permission_code, description in OWNER_PERMISSIONS:
            permission = session.scalar(
                select(Permission).where(Permission.code == permission_code)
            )
            if permission is None:
                permission = Permission(
                    id=uuid4(),
                    code=permission_code,
                    description=description,
                )
                session.add(permission)
                session.flush()
            session.add(RolePermission(role_id=role.id, permission_id=permission.id))
