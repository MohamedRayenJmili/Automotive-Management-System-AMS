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


def test_vehicle_catalog_fitments_and_compact_product_summary(inventory_client):
    client, shop_id, unit_id = inventory_client
    product = client.post(
        f"/api/products?shop_id={shop_id}",
        json={
            "internal_reference": "ABSEL-TEST-1",
            "designation": "Cabin filter",
            "unit_id": str(unit_id),
        },
    )
    assert product.status_code == 201
    product_id = product.json()["id"]

    fitment = client.post(
        f"/api/products/{product_id}/fitments?shop_id={shop_id}",
        json={
            "vehicle": {
                "make": "Renault",
                "model": "Clio",
                "generation": "II",
                "model_code": "X65",
                "body_code": "BB/CB",
                "engine_code": "D4F",
                "engine_description": "1.2 16V",
                "engine_displacement_cc": "1149",
                "fuel_type": "Petrol",
                "power_kw": "55",
                "production_start_year": 1998,
                "production_end_year": 2012,
            },
            "start_year": 2001,
            "end_year": 2009,
            "source_name": "Test catalogue",
            "source_application": "RENAULT CLIO II (BB, CB) 1.2 16V 06/01->",
        },
    )
    assert fitment.status_code == 201, fitment.text
    data = fitment.json()
    assert data["vehicle"]["summary"] == "Renault Clio II 1.2 16V"
    assert data["vehicle"]["body_code"] == "BB/CB"
    assert data["vehicle"]["engine_code"] == "D4F"
    assert data["source_application"].endswith("06/01->")

    product_list = client.get(f"/api/products?shop_id={shop_id}")
    assert product_list.status_code == 200
    assert product_list.json()["items"][0]["vehicle_summaries"] == ["Renault Clio II 1.2 16V"]

    vehicle_list = client.get(f"/api/vehicles?shop_id={shop_id}&search=D4F")
    assert vehicle_list.status_code == 200
    assert len(vehicle_list.json()) == 1
    assert vehicle_list.json()[0]["production_start_year"] == 1998

    second_product = client.post(
        f"/api/products?shop_id={shop_id}",
        json={
            "internal_reference": "ABSEL-TEST-2",
            "designation": "Air filter",
            "unit_id": str(unit_id),
        },
    )
    assert second_product.status_code == 201
    reused_variant = client.post(
        f"/api/products/{second_product.json()['id']}/fitments?shop_id={shop_id}",
        json={"vehicle_id": data["vehicle"]["id"]},
    )
    assert reused_variant.status_code == 201

    duplicate_vehicle = client.post(
        f"/api/vehicles?shop_id={shop_id}",
        json={
            "make": "RENAULT",
            "model": "Clio",
            "generation": "II",
            "model_code": "X65",
            "body_code": "BB/CB",
            "engine_code": "D4F",
            "engine_description": "1.2 16V",
            "engine_displacement_cc": "1149",
            "fuel_type": "Petrol",
            "power_kw": "55",
            "production_start_year": 1998,
            "production_end_year": 2012,
        },
    )
    assert duplicate_vehicle.status_code == 409

    invalid_vehicle = client.post(
        f"/api/vehicles?shop_id={shop_id}",
        json={
            "make": "Renault",
            "model": "Clio",
            "production_start_year": 2012,
            "production_end_year": 2011,
        },
    )
    assert invalid_vehicle.status_code == 422

    duplicate = client.post(
        f"/api/products/{product_id}/fitments?shop_id={shop_id}",
        json={"vehicle_id": data["vehicle"]["id"]},
    )
    assert duplicate.status_code == 409

    invalid_range = client.post(
        f"/api/products/{product_id}/fitments?shop_id={shop_id}",
        json={
            "vehicle_id": data["vehicle"]["id"],
            "start_year": 2010,
            "end_year": 2009,
        },
    )
    assert invalid_range.status_code == 422

    archived = client.patch(
        f"/api/products/{product_id}/fitments/{data['id']}?shop_id={shop_id}",
        json={"is_active": False},
    )
    assert archived.status_code == 200
    assert archived.json()["is_active"] is False
    assert client.get(f"/api/products/{product_id}/fitments?shop_id={shop_id}").json() == []
    assert (
        client.get(f"/api/products?shop_id={shop_id}").json()["items"][0]["vehicle_summaries"] == []
    )
    restored = client.post(
        f"/api/products/{product_id}/fitments?shop_id={shop_id}",
        json={"vehicle_id": data["vehicle"]["id"]},
    )
    assert restored.status_code == 201
    assert restored.json()["id"] == data["id"]
    assert restored.json()["is_active"] is True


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
    second_product = _create_product(client, shop_id, unit_id, reference="PART-002")
    shared_oem_identifier = client.post(
        f"/api/products/{second_product['id']}/identifiers?shop_id={shop_id}",
        json={**identifier_payload, "product_id": second_product["id"], "is_primary": False},
    )
    assert shared_oem_identifier.status_code == 201, shared_oem_identifier.text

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


def test_product_keeps_ht_and_ttc_sale_prices(inventory_client):
    client, shop_id, unit_id = inventory_client
    product = _create_product(
        client,
        shop_id,
        unit_id,
        purchase_price="50",
        sale_price="67.500",
        sale_price_ttc="80.325",
        sale_tax_rate="19",
    )
    assert product["sale_price"] == "67.500"
    assert product["sale_price_ttc"] == "80.325"
    assert product["sale_tax_rate"] == "19.00"

    updated = client.patch(
        f"/api/products/{product['id']}?shop_id={shop_id}",
        json={"sale_price_ttc": "83.025", "sale_tax_rate": "23"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["sale_price"] == "67.500"
    assert updated.json()["sale_price_ttc"] == "83.025"
    assert updated.json()["sale_tax_rate"] == "23.00"

    changed_ht = client.patch(
        f"/api/products/{product['id']}?shop_id={shop_id}",
        json={"sale_price": "70"},
    )
    assert changed_ht.status_code == 200, changed_ht.text
    assert changed_ht.json()["sale_price_ttc"] is None

    invalid = client.patch(
        f"/api/products/{product['id']}?shop_id={shop_id}",
        json={"sale_price_ttc": "-0.001"},
    )
    assert invalid.status_code == 422
    invalid_rate = client.patch(
        f"/api/products/{product['id']}?shop_id={shop_id}",
        json={"sale_tax_rate": "100.01"},
    )
    assert invalid_rate.status_code == 422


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
        "source_location_id": location_id if document_type in ("sale", "quote") else None,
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
        purchase_price="5",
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
        json={"amount": "15.037", "payment_method": "cash"},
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


def test_sale_discount_is_operator_selected_and_respects_minimum_profit(inventory_client):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(
        client, shop_id, unit_id, purchase_price="8", sale_price="10"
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

    cash_sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        settlement_method="cash",
        discount_percent="5",
        lines=[
            {
                "product_id": product["id"],
                "quantity": "2",
                "unit_price": "10",
                "tax_rate": "19",
                "source_location_id": location["id"],
            }
        ],
    )
    cash_validated = client.post(
        f"/api/documents/{cash_sale['id']}/validate?shop_id={shop_id}"
    )
    assert cash_validated.status_code == 200, cash_validated.text
    cash_document = cash_validated.json()
    assert cash_document["discount_percent"] == "5.0000"
    assert cash_document["discount_amount"] == "1.000"
    assert cash_document["tax_amount"] == "3.610"
    assert cash_document["total_amount"] == "22.610"
    assert cash_document["payment_status"] == "paid"
    cash_payments = client.get(
        f"/api/documents/{cash_sale['id']}/payments?shop_id={shop_id}"
    )
    assert cash_payments.status_code == 200
    assert cash_payments.json()[0]["payment_method"] == "cash"
    assert cash_payments.json()[0]["amount"] == "22.610"

    card_sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        settlement_method="card",
        discount_percent="5",
        lines=[
            {
                "product_id": product["id"],
                "quantity": "1",
                "unit_price": "10",
                "tax_rate": "19",
                "source_location_id": location["id"],
            }
        ],
    )
    card_validated = client.post(
        f"/api/documents/{card_sale['id']}/validate?shop_id={shop_id}"
    )
    assert card_validated.status_code == 200, card_validated.text
    assert card_validated.json()["discount_amount"] == "0.500"
    assert card_validated.json()["tax_amount"] == "1.805"
    assert card_validated.json()["total_amount"] == "11.305"
    assert card_validated.json()["payment_status"] == "paid"

    unsafe_sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        discount_percent="15",
        lines=[
            {
                "product_id": product["id"],
                "quantity": "1",
                "unit_price": "10",
                "source_location_id": location["id"],
            }
        ],
    )
    rejected = client.post(
        f"/api/documents/{unsafe_sale['id']}/validate?shop_id={shop_id}"
    )
    assert rejected.status_code == 422
    assert "10% minimum profit" in rejected.json()["detail"]


def test_unknown_cost_allows_no_remise_and_quote_discount_respects_profit_floor(inventory_client):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(client, shop_id, unit_id, sale_price="20")
    receipt = client.post(
        "/api/inventory/transactions",
        json={
            "shop_id": str(shop_id),
            "transaction_type": "initial_stock",
            "product_id": product["id"],
            "quantity": "3",
            "destination_location_id": location["id"],
        },
    )
    assert receipt.status_code == 201, receipt.text

    discounted_sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        discount_percent="1",
    )
    blocked_discount = client.post(
        f"/api/documents/{discounted_sale['id']}/validate?shop_id={shop_id}"
    )
    assert blocked_discount.status_code == 422
    assert "no recorded purchase price" in blocked_discount.json()["detail"]

    no_remise_sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        discount_percent="0",
    )
    sold = client.post(
        f"/api/documents/{no_remise_sale['id']}/validate?shop_id={shop_id}"
    )
    assert sold.status_code == 200, sold.text

    updated_product = client.patch(
        f"/api/products/{product['id']}?shop_id={shop_id}",
        json={"purchase_price": "18"},
    )
    assert updated_product.status_code == 200, updated_product.text
    sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        unit_price="19.8",
    )
    at_minimum = client.post(
        f"/api/documents/{sale['id']}/validate?shop_id={shop_id}"
    )
    assert at_minimum.status_code == 200, at_minimum.text

    quote = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        document_type="quote",
        discount_percent="1.01",
    )
    below_floor = client.post(
        f"/api/documents/{quote['id']}/validate?shop_id={shop_id}"
    )
    assert below_floor.status_code == 422
    assert "10% minimum profit" in below_floor.json()["detail"]


def test_non_assujetti_sales_are_ttc_only_and_reject_vat_rates(inventory_client, monkeypatch):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(
        client, shop_id, unit_id, purchase_price="10", sale_price="20"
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
    assert receipt.status_code == 201, receipt.text

    invalid = client.post(
        "/api/documents",
        json={
            "shop_id": str(shop_id),
            "document_type": "sale",
            "tax_mode": "non_assujetti",
            "lines": [
                {
                    "product_id": product["id"],
                    "quantity": "1",
                    "unit_price": "20",
                    "tax_rate": "19",
                    "source_location_id": location["id"],
                }
            ],
        },
    )
    assert invalid.status_code == 422

    sale = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        tax_mode="non_assujetti",
        settlement_method="cash",
        discount_percent="5",
        lines=[
            {
                "product_id": product["id"],
                "quantity": "1",
                "unit_price": "20",
                "tax_rate": "0",
                "source_location_id": location["id"],
            }
        ],
    )
    validated = client.post(f"/api/documents/{sale['id']}/validate?shop_id={shop_id}")
    assert validated.status_code == 200, validated.text
    assert validated.json()["tax_mode"] == "non_assujetti"
    assert validated.json()["discount_amount"] == "1.000"
    assert validated.json()["tax_amount"] == "0.000"
    assert validated.json()["total_amount"] == "19.000"

    rendered_html = []

    class TestRenderer:
        def __init__(self, string, base_url):
            rendered_html.append(string)

        def write_pdf(self):
            return b"%PDF-test"

    monkeypatch.setitem(
        sys.modules, "weasyprint", type("RendererModule", (), {"HTML": TestRenderer})
    )
    pdf_response = client.get(f"/api/documents/{sale['id']}/pdf?shop_id={shop_id}")
    assert pdf_response.status_code == 200, pdf_response.text
    assert "PU TTC" in rendered_html[0]
    assert "Total TTC" in rendered_html[0]
    assert "TVA" not in rendered_html[0]
    assert "H.T." not in rendered_html[0]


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
    product = _create_product(
        client, shop_id, unit_id, purchase_price="1", sale_price="2"
    )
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
            assert "<h1>BON D'ACHAT" in string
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


def test_quote_validation_preserves_stock_and_prints_as_devis(inventory_client, monkeypatch):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(
        client, shop_id, unit_id, purchase_price="10", sale_price="20"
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

    before = client.get(f"/api/inventory/balances?shop_id={shop_id}").json()
    quote = _create_document(
        client,
        shop_id,
        product["id"],
        location["id"],
        document_type="quote",
        quantity="2",
    )
    validated = client.post(f"/api/documents/{quote['id']}/validate?shop_id={shop_id}")
    assert validated.status_code == 200, validated.text
    assert validated.json()["document_number"].startswith("DEV-")
    assert client.get(f"/api/inventory/balances?shop_id={shop_id}").json() == before

    printed_html = []

    class TestRenderer:
        def __init__(self, string, base_url):
            printed_html.append(string)

        def write_pdf(self):
            return b"%PDF-test"

    monkeypatch.setitem(
        sys.modules, "weasyprint", type("RendererModule", (), {"HTML": TestRenderer})
    )
    response = client.get(f"/api/documents/{quote['id']}/pdf?shop_id={shop_id}")
    assert response.status_code == 200, response.text
    assert "<h1>DEVIS DEV-" in printed_html[0]
    assert "DUPLICATA" not in printed_html[0]


def test_reprinting_invoice_adds_full_page_duplicata_watermark(inventory_client, monkeypatch):
    client, shop_id, unit_id = inventory_client
    location = _create_location(client, shop_id)
    product = _create_product(
        client, shop_id, unit_id, purchase_price="10", sale_price="20"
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
    assert receipt.status_code == 201, receipt.text
    invoice = _create_document(client, shop_id, product["id"], location["id"])
    validated = client.post(f"/api/documents/{invoice['id']}/validate?shop_id={shop_id}")
    assert validated.status_code == 200, validated.text

    printed_html = []

    class TestRenderer:
        def __init__(self, string, base_url):
            printed_html.append(string)

        def write_pdf(self):
            return b"%PDF-test"

    monkeypatch.setitem(
        sys.modules, "weasyprint", type("RendererModule", (), {"HTML": TestRenderer})
    )
    pdf_url = f"/api/documents/{invoice['id']}/pdf?shop_id={shop_id}"
    first_print = client.get(pdf_url)
    second_print = client.get(pdf_url)
    assert first_print.status_code == 200, first_print.text
    assert second_print.status_code == 200, second_print.text
    assert "<h1>FACTURE VTE-" in printed_html[0]
    assert "DUPLICATA" not in printed_html[0]
    assert '<div class="watermark">DUPLICATA</div>' in printed_html[1]
