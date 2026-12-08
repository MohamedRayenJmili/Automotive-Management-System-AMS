from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.security import hash_password
from app.main import app
from app.models import (
    Base,
    Organization,
    Permission,
    Role,
    RolePermission,
    Shop,
    Unit,
    User,
    UserShopRole,
)


@pytest.fixture
def inventory_client(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "test-secret-key-with-at-least-32-characters")
    monkeypatch.setattr(settings, "bootstrap_admin_password", None)
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        execution_options={
            "schema_translate_map": {
                "core": None,
                "catalog": None,
                "inventory": None,
                "system": None,
            }
        },
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    organization_id = uuid4()
    shop_id = uuid4()
    user_id = uuid4()
    role_id = uuid4()
    unit_id = uuid4()
    permission_codes = (
        "catalog.product.read",
        "catalog.product.write",
        "inventory.location.read",
        "inventory.location.write",
        "inventory.balance.read",
        "inventory.transaction.post",
    )
    with test_sessions.begin() as session:
        session.add(Organization(id=organization_id, name="Test organization"))
        session.add(
            Shop(
                id=shop_id,
                organization_id=organization_id,
                name="Test shop",
                code="TEST",
            )
        )
        user = User(
            id=user_id,
            organization_id=organization_id,
            username="owner",
            password_hash=hash_password("test-password"),
            full_name="Test Owner",
            is_active=True,
        )
        role = Role(
            id=role_id,
            organization_id=organization_id,
            name="Administrator",
            is_active=True,
        )
        session.add_all((user, role))
        session.flush()
        session.add(Unit(id=unit_id, code="piece", name="Piece", decimal_places=0))
        session.add(
            UserShopRole(
                organization_id=organization_id,
                user_id=user_id,
                shop_id=shop_id,
                role_id=role_id,
                assigned_by=user_id,
            )
        )
        for code in permission_codes:
            permission_id = uuid4()
            session.add(Permission(id=permission_id, code=code, description=code))
            session.add(RolePermission(role_id=role_id, permission_id=permission_id))

    def override_get_db():
        with test_sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login",
            json={"username": "owner", "password": "test-password"},
        )
        assert response.status_code == 200
        token = response.json()["access_token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, shop_id, unit_id
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_inventory_receipt_transfer_issue_and_movement_history(inventory_client):
    client, shop_id, unit_id = inventory_client
    first_location = client.post(
        "/api/locations",
        json={"shop_id": str(shop_id), "location_code": "A1", "name": "Shelf A1"},
    )
    second_location = client.post(
        "/api/locations",
        json={"shop_id": str(shop_id), "location_code": "B3", "name": "Shelf B3"},
    )
    assert first_location.status_code == 201
    assert second_location.status_code == 201
    first_location_id = first_location.json()["id"]
    second_location_id = second_location.json()["id"]

    product = client.post(
        f"/api/products?shop_id={shop_id}",
        json={
            "internal_reference": "FILTER-001",
            "designation": "Oil filter",
            "unit_id": str(unit_id),
            "minimum_stock": "2",
        },
    )
    assert product.status_code == 201
    product_id = product.json()["id"]

    receipt = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "initial_stock",
            "product_id": product_id,
            "quantity": "10",
            "destination_location_id": first_location_id,
            "reference_number": "OPENING-1",
        },
    )
    assert receipt.status_code == 201
    balances = client.get(f"/api/inventory/balances?shop_id={shop_id}").json()
    assert balances[0]["quantity"] == "10.000"

    transfer = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "transfer",
            "product_id": product_id,
            "quantity": "3",
            "source_location_id": first_location_id,
            "destination_location_id": second_location_id,
        },
    )
    assert transfer.status_code == 201, transfer.text

    issue = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "issue",
            "product_id": product_id,
            "quantity": "2",
            "source_location_id": second_location_id,
            "reason": "Prototype test",
        },
    )
    assert issue.status_code == 201

    balances = client.get(f"/api/inventory/balances?shop_id={shop_id}")
    assert balances.status_code == 200
    quantities = {item["location_code"]: item["quantity"] for item in balances.json()}
    assert quantities == {"A1": "7.000", "B3": "1.000"}

    movement_history = client.get(
        f"/api/inventory/movements?shop_id={shop_id}&product_id={product_id}"
    )
    assert movement_history.status_code == 200
    assert len(movement_history.json()) == 3

    listed_products = client.get(f"/api/products?shop_id={shop_id}&search=filter")
    assert listed_products.status_code == 200
    assert listed_products.json()["total"] == 1
    assert Decimal(listed_products.json()["items"][0]["stock_quantity"]) == Decimal("8.000")


def test_issue_cannot_create_negative_balance_or_ledger_entry(inventory_client):
    client, shop_id, unit_id = inventory_client
    location = client.post(
        "/api/locations",
        json={"shop_id": str(shop_id), "location_code": "A1", "name": "Shelf A1"},
    ).json()
    product = client.post(
        f"/api/products?shop_id={shop_id}",
        json={
            "internal_reference": "FILTER-002",
            "designation": "Air filter",
            "unit_id": str(unit_id),
        },
    ).json()

    response = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "issue",
            "product_id": product["id"],
            "quantity": "1",
            "source_location_id": location["id"],
        },
    )
    assert response.status_code == 409
    assert client.get(f"/api/inventory/balances?shop_id={shop_id}").json() == []
    assert (
        client.get(f"/api/inventory/movements?shop_id={shop_id}&product_id={product['id']}").json()
        == []
    )


def test_routes_are_mounted_once_under_api():
    paths = app.openapi()["paths"]
    assert any(path == "/api/health" for path in paths)
    assert not any(path.startswith("/api/api") for path in paths)


def test_login_rejects_incorrect_password(inventory_client):
    client, _, _ = inventory_client
    response = client.post(
        "/api/auth/login",
        json={"username": "owner", "password": "incorrect"},
    )
    assert response.status_code == 401


def test_shop_scoping_and_token_validation(inventory_client):
    client, _, _ = inventory_client
    unknown_shop = uuid4()
    scoped = client.get(f"/api/products?shop_id={unknown_shop}")
    assert scoped.status_code == 403

    client.headers["Authorization"] = "Bearer not-a-valid-token"
    invalid_token = client.get(f"/api/products?shop_id={unknown_shop}")
    assert invalid_token.status_code == 401


def test_only_administrators_can_create_staff_accounts(inventory_client):
    client, shop_id, _ = inventory_client
    assert client.get("/api/auth/me").json()["is_admin"] is True

    response = client.post(
        "/api/users",
        json={
            "username": "warehouse",
            "full_name": "Warehouse Staff",
            "password": "SecureStaffPass1",
            "shop_id": str(shop_id),
        },
    )
    assert response.status_code == 201, response.text
    created_user = response.json()
    assert created_user["username"] == "warehouse"
    assert created_user["is_admin"] is False

    staff_login = client.post(
        "/api/auth/login",
        json={"username": "warehouse", "password": "SecureStaffPass1"},
    )
    assert staff_login.status_code == 200
    assert staff_login.json()["user"]["is_admin"] is False
    assert staff_login.json()["shops"] == [str(shop_id)]

    duplicate = client.post(
        "/api/users",
        json={
            "username": "WAREHOUSE",
            "full_name": "Duplicate Account",
            "password": "SecureStaffPass3",
            "shop_id": str(shop_id),
        },
    )
    assert duplicate.status_code == 409

    client.headers["Authorization"] = f"Bearer {staff_login.json()['access_token']}"
    denied = client.post(
        "/api/users",
        json={
            "username": "another",
            "full_name": "Another Staff Member",
            "password": "SecureStaffPass2",
            "shop_id": str(shop_id),
        },
    )
    assert denied.status_code == 403
