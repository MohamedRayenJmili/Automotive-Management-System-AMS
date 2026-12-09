import sys
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db
from app.bootstrap import OWNER_PERMISSIONS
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
    monkeypatch.setattr(settings, "bootstrap_admin_username", "owner")
    monkeypatch.setattr(settings, "environment", "development")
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
                "commerce": None,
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
    permission_codes = tuple(code for code, _ in OWNER_PERMISSIONS)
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
    with TestClient(app, client=("127.0.0.1", 12345)) as client:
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
    assert "/api/reports/monthly-summary" in paths
    assert "/api/audit-logs" in paths


def test_login_rejects_incorrect_password(inventory_client):
    client, _, _ = inventory_client
    response = client.post(
        "/api/auth/login",
        json={"username": "owner", "password": "incorrect"},
    )
    assert response.status_code == 401


def test_local_admin_password_reset_updates_login(inventory_client):
    client, _, _ = inventory_client
    response = client.post(
        "/api/auth/admin-password-reset",
        json={
            "new_password": "NewLocalPass123",
            "confirm_password": "NewLocalPass123",
        },
    )
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "owner", "password": "NewLocalPass123"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "owner", "password": "test-password"},
        ).status_code
        == 401
    )


def test_local_admin_password_reset_rejects_remote_requests(inventory_client):
    client, _, _ = inventory_client
    remote_client = TestClient(app, client=("192.0.2.10", 12345))
    response = remote_client.post(
        "/api/auth/admin-password-reset",
        json={
            "new_password": "NewLocalPass123",
            "confirm_password": "NewLocalPass123",
        },
    )
    assert response.status_code == 403


def test_local_admin_password_reset_is_disabled_outside_development(inventory_client, monkeypatch):
    client, _, _ = inventory_client
    monkeypatch.setattr(settings, "environment", "production")
    response = client.post(
        "/api/auth/admin-password-reset",
        json={
            "new_password": "NewLocalPass123",
            "confirm_password": "NewLocalPass123",
        },
    )
    assert response.status_code == 403


def test_local_admin_password_reset_requires_matching_passwords(inventory_client):
    client, _, _ = inventory_client
    response = client.post(
        "/api/auth/admin-password-reset",
        json={
            "new_password": "NewLocalPass123",
            "confirm_password": "DifferentPassword1",
        },
    )
    assert response.status_code == 422


def test_catalog_brands_categories_identifiers_and_margin_price_calculator(inventory_client):
    client, shop_id, unit_id = inventory_client
    brand = client.post(
        f"/api/brands?shop_id={shop_id}",
        json={"name": "IVECO"},
    )
    assert brand.status_code == 201, brand.text
    duplicate_brand = client.post(
        f"/api/brands?shop_id={shop_id}",
        json={"name": "iveco"},
    )
    assert duplicate_brand.status_code == 409

    parent = client.post(
        f"/api/categories?shop_id={shop_id}",
        json={"name": "Engine"},
    )
    assert parent.status_code == 201, parent.text
    child = client.post(
        f"/api/categories?shop_id={shop_id}",
        json={"name": "Filters", "parent_category_id": parent.json()["id"]},
    )
    assert child.status_code == 201, child.text

    product = _create_product(
        client,
        shop_id,
        unit_id,
        brand_id=brand.json()["id"],
        category_id=child.json()["id"],
    )
    identifier_payload = {
        "product_id": product["id"],
        "identifier_type": "oem",
        "identifier_value": "  500054701 ",
        "source_brand_id": brand.json()["id"],
        "is_primary": True,
    }
    identifier = client.post(
        f"/api/products/{product['id']}/identifiers?shop_id={shop_id}",
        json=identifier_payload,
    )
    assert identifier.status_code == 201, identifier.text
    assert identifier.json()["identifier_value"] == "500054701"
    duplicate_identifier = client.post(
        f"/api/products/{product['id']}/identifiers?shop_id={shop_id}",
        json=identifier_payload,
    )
    assert duplicate_identifier.status_code == 409
    assert (
        len(client.get(f"/api/products/{product['id']}/identifiers?shop_id={shop_id}").json()) == 1
    )

    calculation = client.post(
        "/api/pricing/calculate",
        json={
            "purchase_price": "100",
            "target_margin_percent": "25",
            "tax_rate": "19",
        },
    )
    assert calculation.status_code == 200, calculation.text
    assert calculation.json()["sale_price_excluding_tax"] == "133.333"
    assert calculation.json()["sale_price_including_tax"] == "158.666"
    invalid_margin = client.post(
        "/api/pricing/calculate",
        json={"purchase_price": "100", "target_margin_percent": "100"},
    )
    assert invalid_margin.status_code == 422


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
    audit_denied = client.get(f"/api/audit-logs?shop_id={shop_id}")
    assert audit_denied.status_code == 403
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


def _create_location(client, shop_id, code="A1"):
    response = client.post(
        "/api/locations",
        json={"shop_id": str(shop_id), "location_code": code, "name": f"Shelf {code}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_product(client, shop_id, unit_id, reference="PART-001", **fields):
    payload = {
        "internal_reference": reference,
        "designation": f"Part {reference}",
        "unit_id": str(unit_id),
        **fields,
    }
    response = client.post(f"/api/products?shop_id={shop_id}", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _create_party(client, shop_id, name, party_type):
    response = client.post(
        f"/api/parties?shop_id={shop_id}",
        json={"display_name": name, "party_type": party_type},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_document(
    client,
    shop_id,
    product_id,
    location_id,
    document_type="sale",
    quantity="1",
    unit_price=None,
    lines=None,
    **fields,
):
    line = {
        "product_id": product_id,
        "quantity": quantity,
        "source_location_id": location_id if document_type == "sale" else None,
        "destination_location_id": location_id if document_type == "purchase" else None,
    }
    if unit_price is not None:
        line["unit_price"] = unit_price
    payload = {
        "shop_id": str(shop_id),
        "document_type": document_type,
        "lines": lines or [line],
        **fields,
    }
    response = client.post("/api/documents", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_sale_document_rounding_payments_cancellation_and_monthly_summary(inventory_client):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(
        client,
        shop_id,
        unit_id,
        sale_price="10.001",
        minimum_stock="2",
    )
    receipt = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "initial_stock",
            "product_id": product["id"],
            "quantity": "5",
            "destination_location_id": location["id"],
        },
    )
    assert receipt.status_code == 201, receipt.text

    document = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        quantity="2",
        discount_percent="10",
        stamp_amount="1.234",
        lines=[
            {
                "product_id": product["id"],
                "quantity": "2",
                "tax_rate": "19",
                "source_location_id": location["id"],
            }
        ],
    )
    validated = client.post(f"/api/documents/{document['id']}/validate?shop_id={shop_id}")
    assert validated.status_code == 200, validated.text
    validated_doc = validated.json()
    assert validated_doc["document_number"].startswith("VTE-")
    assert validated_doc["subtotal"] == "20.002"
    assert validated_doc["discount_amount"] == "2.000"
    assert validated_doc["tax_amount"] == "3.420"
    assert validated_doc["total_amount"] == "22.656"
    assert validated_doc["payment_status"] == "unpaid"

    usd_document = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        currency="USD",
    )
    usd_validated = client.post(f"/api/documents/{usd_document['id']}/validate?shop_id={shop_id}")
    assert usd_validated.status_code == 200, usd_validated.text

    payment = client.post(
        f"/api/documents/{document['id']}/payments?shop_id={shop_id}",
        json={"amount": "10", "payment_method": "cash"},
    )
    assert payment.status_code == 201, payment.text
    overpayment = client.post(
        f"/api/documents/{document['id']}/payments?shop_id={shop_id}",
        json={"amount": "12.657", "payment_method": "cash"},
    )
    assert overpayment.status_code == 422

    now = datetime.now(UTC)
    summary = client.get(
        f"/api/reports/monthly-summary?shop_id={shop_id}&year={now.year}&month={now.month}"
    )
    assert summary.status_code == 200, summary.text
    assert summary.json()["sales_document_count"] == 1
    assert summary.json()["sales_total"] == "22.656"
    assert summary.json()["payments_received"] == "10.000"
    assert summary.json()["is_official_tax_declaration"] is False
    usd_summary = client.get(
        f"/api/reports/monthly-summary?shop_id={shop_id}&year={now.year}&month={now.month}"
        "&currency=usd"
    )
    assert usd_summary.status_code == 200, usd_summary.text
    assert usd_summary.json()["sales_document_count"] == 1
    assert usd_summary.json()["currency"] == "USD"

    balance = client.get(f"/api/inventory/balances?shop_id={shop_id}").json()
    assert balance[0]["quantity"] == "2.000"
    payment_id = payment.json()["id"]
    reversed_payment = client.post(
        f"/api/payments/{payment_id}/reverse?shop_id={shop_id}",
        json={"reason": "Payment entered in error"},
    )
    assert reversed_payment.status_code == 200
    blank_reason = client.post(
        f"/api/documents/{document['id']}/cancel?shop_id={shop_id}&reason=%20%20%20"
    )
    assert blank_reason.status_code == 422
    cancelled = client.post(
        f"/api/documents/{document['id']}/cancel?shop_id={shop_id}&reason=Customer%20return"
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert client.get(f"/api/inventory/balances?shop_id={shop_id}").json()[0]["quantity"] == "4.000"
    audit = client.get(f"/api/audit-logs?shop_id={shop_id}&limit=100")
    assert audit.status_code == 200, audit.text
    assert any(item["action"] == "commerce.document.cancelled" for item in audit.json())


def test_purchase_document_receives_stock_and_allocates_number(inventory_client):
    client, shop_id, unit_id = inventory_client
    supplier = _create_party(client, shop_id, "Parts supplier", "supplier")
    location = _create_location(client, shop_id)
    product = _create_product(client, shop_id, unit_id, purchase_price="5")

    first = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        document_type="purchase",
        quantity="4",
        unit_price="5",
        third_party_id=supplier["id"],
    )
    first_result = client.post(f"/api/documents/{first['id']}/validate?shop_id={shop_id}")
    assert first_result.status_code == 200, first_result.text
    assert first_result.json()["document_number"].startswith("ACH-")

    second = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        document_type="purchase",
        quantity="2",
        unit_price="8",
        third_party_id=supplier["id"],
    )
    second_result = client.post(f"/api/documents/{second['id']}/validate?shop_id={shop_id}")
    assert second_result.status_code == 200, second_result.text

    listed = client.get(f"/api/products?shop_id={shop_id}&search={product['internal_reference']}")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["purchase_price"] == "5.000"
    assert client.get(f"/api/inventory/balances?shop_id={shop_id}").json()[0]["quantity"] == "6.000"

    sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        quantity="6",
        unit_price="10",
    )
    sold = client.post(f"/api/documents/{sale['id']}/validate?shop_id={shop_id}")
    assert sold.status_code == 200, sold.text
    cannot_cancel = client.post(
        f"/api/documents/{second['id']}/cancel?shop_id={shop_id}&reason=Stock%20already%20sold"
    )
    assert cannot_cancel.status_code == 409
    assert (
        client.get(f"/api/documents/{second['id']}?shop_id={shop_id}").json()["status"]
        == "validated"
    )
    assert client.get(f"/api/inventory/balances?shop_id={shop_id}").json()[0]["quantity"] == "0.000"


def test_draft_document_edit_and_insufficient_stock_rollback(inventory_client):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(client, shop_id, unit_id, sale_price="2")
    draft = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        quantity="2",
    )
    updated = client.put(
        f"/api/documents/{draft['id']}",
        json={
            "shop_id": str(shop_id),
            "document_type": "sale",
            "lines": [
                {
                    "product_id": product["id"],
                    "quantity": "1",
                    "unit_price": "3",
                    "source_location_id": location["id"],
                }
            ],
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["total_amount"] == "3.000"

    rejected = client.post(f"/api/documents/{draft['id']}/validate?shop_id={shop_id}")
    assert rejected.status_code == 409
    unchanged = client.get(f"/api/documents/{draft['id']}?shop_id={shop_id}")
    assert unchanged.status_code == 200
    assert unchanged.json()["status"] == "draft"
    assert unchanged.json()["document_number"] is None
    assert (
        client.get(f"/api/inventory/movements?shop_id={shop_id}&product_id={product['id']}").json()
        == []
    )


def test_party_type_is_enforced_for_business_documents(inventory_client):
    client, shop_id, unit_id = inventory_client
    customer = _create_party(client, shop_id, "Retail customer", "customer")
    updated = client.patch(
        f"/api/parties/{customer['id']}?shop_id={shop_id}",
        json={"display_name": "Retail customer updated", "phone": "+21600000000"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["display_name"] == "Retail customer updated"
    assert len(client.get(f"/api/parties?shop_id={shop_id}&party_type=customer").json()) == 1
    location = _create_location(client, shop_id)
    product = _create_product(client, shop_id, unit_id, purchase_price="4")
    response = client.post(
        "/api/documents",
        json={
            "shop_id": str(shop_id),
            "document_type": "purchase",
            "third_party_id": customer["id"],
            "lines": [
                {
                    "product_id": product["id"],
                    "quantity": "1",
                    "unit_price": "4",
                    "destination_location_id": location["id"],
                }
            ],
        },
    )
    assert response.status_code == 422


def test_stock_alert_valuation_and_stocktake_reconciliation(inventory_client):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(
        client,
        shop_id,
        unit_id,
        purchase_price="4",
        minimum_stock="3",
    )
    receipt = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "initial_stock",
            "product_id": product["id"],
            "quantity": "2",
            "destination_location_id": location["id"],
        },
    )
    assert receipt.status_code == 201

    alerts = client.get(f"/api/inventory/alerts?shop_id={shop_id}")
    assert alerts.status_code == 200
    assert alerts.json()[0]["shortage_quantity"] == "1.000"
    valuation = client.get(f"/api/inventory/valuation?shop_id={shop_id}")
    assert valuation.status_code == 200
    assert Decimal(valuation.json()["total_valued"]) == Decimal("8.000")

    created = client.post("/api/inventory/stocktakes", json={"shop_id": str(shop_id)})
    assert created.status_code == 201, created.text
    stocktake = created.json()
    assert stocktake["items"][0]["expected_quantity"] == "2.000"
    count = client.put(
        f"/api/inventory/stocktakes/{stocktake['id']}/items/{stocktake['items'][0]['id']}"
        f"?shop_id={shop_id}",
        json={"counted_quantity": "1"},
    )
    assert count.status_code == 200, count.text
    posted = client.post(f"/api/inventory/stocktakes/{stocktake['id']}/post?shop_id={shop_id}")
    assert posted.status_code == 200, posted.text
    assert posted.json()["status"] == "posted"
    assert client.get(f"/api/inventory/balances?shop_id={shop_id}").json()[0]["quantity"] == "1.000"


def test_import_preview_rejects_all_rows_then_imports_atomically(inventory_client):
    client, shop_id, _ = inventory_client
    duplicate_file = (
        b"internal_reference,designation,unit_code,brand,category,purchase_price,sale_price\n"
        b"NEW-001,New part,piece,IVECO,Filters,5,10\n"
        b"NEW-001,Duplicate part,piece,IVECO,Filters,5,10\n"
    )
    preview = client.post(
        f"/api/catalog/imports/preview?shop_id={shop_id}",
        files={"upload": ("parts.csv", duplicate_file, "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["row_count"] == 2
    assert preview.json()["error_count"] == 1

    rejected = client.post(
        f"/api/catalog/imports?shop_id={shop_id}",
        files={"upload": ("parts.csv", duplicate_file, "text/csv")},
    )
    assert rejected.status_code == 422
    assert client.get(f"/api/products?shop_id={shop_id}&search=NEW-001").json()["total"] == 0

    valid_file = (
        b"internal_reference,designation,unit_code,brand,category,purchase_price,sale_price\n"
        b"NEW-002,New part,piece,IVECO,Filters,5,10\n"
    )
    imported = client.post(
        f"/api/catalog/imports?shop_id={shop_id}",
        files={"upload": ("parts.csv", valid_file, "text/csv")},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["imported_count"] == 1
    assert client.get(f"/api/catalog/imports?shop_id={shop_id}").json()[0]["row_count"] == 1
    assert len(client.get(f"/api/brands?shop_id={shop_id}").json()) == 1

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["internal_reference", "designation", "unit_code"])
    worksheet.append(["XLSX-001", "Workbook part", "piece"])
    workbook_buffer = BytesIO()
    workbook.save(workbook_buffer)
    xlsx_preview = client.post(
        f"/api/catalog/imports/preview?shop_id={shop_id}",
        files={
            "upload": (
                "parts.xlsx",
                workbook_buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert xlsx_preview.status_code == 200, xlsx_preview.text
    assert xlsx_preview.json()["valid_count"] == 1


def test_import_preview_returns_client_error_for_invalid_xlsx(inventory_client):
    client, shop_id, _ = inventory_client
    response = client.post(
        f"/api/catalog/imports/preview?shop_id={shop_id}",
        files={"upload": ("not-a-workbook.xlsx", b"not a zip file", "application/octet-stream")},
    )
    assert response.status_code == 422


def test_pdf_reports_missing_optional_renderer(inventory_client, monkeypatch):
    client, shop_id, unit_id = inventory_client
    supplier = _create_party(client, shop_id, "Parts supplier", "supplier")
    location = _create_location(client, shop_id)
    product = _create_product(client, shop_id, unit_id, purchase_price="4")
    document = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        document_type="purchase",
        unit_price="4",
        third_party_id=supplier["id"],
    )
    validated = client.post(f"/api/documents/{document['id']}/validate?shop_id={shop_id}")
    assert validated.status_code == 200, validated.text
    monkeypatch.setitem(sys.modules, "weasyprint", None)
    response = client.get(f"/api/documents/{document['id']}/pdf?shop_id={shop_id}")
    assert response.status_code == 503
    assert "optional backend[pdf] extra" in response.json()["detail"]

    class TestRenderer:
        def __init__(self, string, base_url):
            assert "<h1>Purchase document</h1>" in string
            assert base_url is None

        def write_pdf(self):
            return b"%PDF-test"

    monkeypatch.setitem(
        sys.modules, "weasyprint", type("RendererModule", (), {"HTML": TestRenderer})
    )
    rendered = client.get(f"/api/documents/{document['id']}/pdf?shop_id={shop_id}")
    assert rendered.status_code == 200
    assert rendered.headers["content-type"] == "application/pdf"
    assert rendered.content.startswith(b"%PDF")
