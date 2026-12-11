# AMS Database Design

**Status:** Baseline design with implemented, versioned extensions
**Scope:** Inventory foundation and catalog extensions
**Database target:** PostgreSQL (major version to be selected before Phase 2)

This document records the original database design and its business constraints. The repository now contains the FastAPI application and versioned Alembic schema. Vehicle specifications and product fitments were added as an empty catalog extension in migration `0007_vehicle_fitments`; see Section 5.2. No external fitment dataset is seeded by that migration.

## 1. Decision status

### Confirmed by the project specification

- V1 is an inventory application for an initially single-shop, local-first deployment.
- The architecture is a modular monolith; PostgreSQL is the proposed database.
- Products must not store an independently editable current-stock quantity.
- Stock changes must be traceable, transactional, and attributable.
- Posted inventory history must not be silently edited or deleted.
- One organization may own multiple shops; the design must not preclude that model.
- The initial inventory foundation did not include vehicle compatibility. Vehicle compatibility was added later as a catalog extension; distributed synchronization remains out of scope.
- No migration may modify the source SQLite database; migration must be repeatable and report unmapped records.

### Proposed design decisions in this document

- Keep the requested logical PostgreSQL schemas: `core`, `catalog`, `inventory`, and `system`.
- Use UUID primary keys for business entities. Use a composite key for `inventory.stock_balances`, whose identity is the shop/product/location tuple.
- Scope products, brands, categories, users, and roles to an organization. Scope locations, balances, transactions, and stocktakes to a shop.
- Use a movement ledger as the source for reconciliation and balances as a transactionally maintained operational projection.
- Store inventory quantities as `NUMERIC(18,3)` initially. This precision is provisional and requires owner approval.
- Treat units as shared reference data seeded by migrations; prohibit unit deletion or code changes after use.
- Permit OEM references to identify multiple products while preventing duplicate OEM rows on the same product/source-brand; keep other identifier types unique within organization/type/source-brand scope.
- Record quantities on transaction lines as positive magnitudes; direction is expressed by the source and destination locations.

### Decisions requiring owner approval

See [Section 10](#10-open-business-and-architecture-decisions). In particular, negative-stock behavior, fractional quantities, identifier scope, product ownership across shops, and stocktake posting policy must be decided before implementing inventory writes.

## 2. Scope and schema boundaries

The initial V1 foundation centered on inventory. The current schema also includes Phase 4 commerce and the vehicle-fitment catalog extension. Distributed synchronization and external catalog integrations remain out of scope.

| PostgreSQL schema | Responsibility |
|---|---|
| `core` | Organizations, shops, users, role and permission assignments |
| `catalog` | Organization-scoped products, brands, categories, identifiers, vehicle variants, product fitments, and shared units |
| `inventory` | Locations, balances, transaction ledger, and stocktaking |
| `system` | Audit events and scoped application settings |

Use schema-qualified table names in migrations and SQLAlchemy metadata. Do not rely on an implicit `search_path` for security boundaries. The application connects through the backend only; browser clients never receive database credentials.

## 3. Conventions and PostgreSQL types

- UUID identifiers use `UUID`; generate them in the application or with `gen_random_uuid()` after verifying the selected PostgreSQL version and extension policy.
- All timestamps are `TIMESTAMPTZ`; application inputs and outputs use UTC-aware datetimes.
- Human-readable identifiers use `TEXT` with `NOT NULL` and non-blank checks where required. Normalize comparisons in unique indexes rather than silently altering the displayed value.
- Quantities use `NUMERIC(18,3)`, never floating point. The scale is provisional and may be changed after confirming business units and source data.
- Flexible audit/settings payloads use `JSONB`. They must not be used as a substitute for relational columns or to store secrets.
- Active/inactive lifecycle flags are `BOOLEAN NOT NULL DEFAULT TRUE`; historical records are retained and archived/deactivated instead of deleted.
- `created_at` and `updated_at` are UTC-aware. `updated_at` must be maintained consistently by the application or a narrowly scoped database trigger.
- Use `ON DELETE RESTRICT` for business history and referenced catalog records. Do not cascade-delete organizations, shops, products, users, transactions, or stocktakes.

## 4. Entity relationship diagram

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ SHOPS : owns
    ORGANIZATIONS ||--o{ USERS : employs
    ORGANIZATIONS ||--o{ ROLES : defines
    USERS ||--o{ USER_SHOP_ROLES : receives
    SHOPS ||--o{ USER_SHOP_ROLES : scopes
    ROLES ||--o{ USER_SHOP_ROLES : grants
    ROLES ||--o{ ROLE_PERMISSIONS : contains
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : describes

    ORGANIZATIONS ||--o{ PRODUCTS : owns
    ORGANIZATIONS ||--o{ BRANDS : defines
    ORGANIZATIONS ||--o{ CATEGORIES : defines
    CATEGORIES o|--o{ CATEGORIES : parent_of
    BRANDS o|--o{ PRODUCTS : brands
    CATEGORIES o|--o{ PRODUCTS : classifies
    UNITS ||--o{ PRODUCTS : measures
    PRODUCTS ||--o{ PRODUCT_IDENTIFIERS : identified_by
    BRANDS o|--o{ PRODUCT_IDENTIFIERS : identifier_source
    ORGANIZATIONS ||--o{ VEHICLES : catalogs
    PRODUCTS ||--o{ PRODUCT_VEHICLE_FITMENTS : fits
    VEHICLES ||--o{ PRODUCT_VEHICLE_FITMENTS : matched_by

    SHOPS ||--o{ STORAGE_LOCATIONS : contains
    STORAGE_LOCATIONS o|--o{ STORAGE_LOCATIONS : parent_of
    SHOPS ||--o{ STOCK_BALANCES : holds
    PRODUCTS ||--o{ STOCK_BALANCES : counted_in
    STORAGE_LOCATIONS ||--o{ STOCK_BALANCES : located_at

    SHOPS ||--o{ INVENTORY_TRANSACTIONS : records
    USERS ||--o{ INVENTORY_TRANSACTIONS : performs
    INVENTORY_TRANSACTIONS ||--|{ INVENTORY_TRANSACTION_LINES : contains
    PRODUCTS ||--o{ INVENTORY_TRANSACTION_LINES : moves
    STORAGE_LOCATIONS o|--o{ INVENTORY_TRANSACTION_LINES : source_or_destination
    SHOPS ||--o{ STOCKTAKING_SESSIONS : counts
    STOCKTAKING_SESSIONS ||--o{ STOCKTAKING_ITEMS : contains
    PRODUCTS ||--o{ STOCKTAKING_ITEMS : counted
    STORAGE_LOCATIONS ||--o{ STOCKTAKING_ITEMS : counted_at
```

`USER_SHOP_ROLES` and `ROLE_PERMISSIONS` are associative entities. A user may receive different roles in different shops. A product belongs to an organization and may have stock in more than one shop of that organization.

## 5. Proposed table definitions

The following definitions are logical proposals, not executable DDL. Unless otherwise noted, UUID primary keys are `NOT NULL`; foreign keys use `ON UPDATE RESTRICT ON DELETE RESTRICT`. Audit timestamps are `TIMESTAMPTZ NOT NULL DEFAULT now()`.

### 5.1 `core` schema

#### `core.organizations`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `name` | `TEXT` | Required, non-blank display name |
| `legal_name` | `TEXT` | Optional |
| `registration_number` | `TEXT` | Optional; uniqueness policy depends on jurisdiction |
| `tax_identifier` | `TEXT` | Optional; uniqueness policy depends on jurisdiction |
| `address` | `TEXT` | Optional |
| `phone` | `TEXT` | Optional |
| `email` | `TEXT` | Optional |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Unique: `id` and any future approved organization code. Do not assume tax/registration values are globally unique without jurisdiction and data-cleanup rules.

#### `core.shops`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required FK to `core.organizations` |
| `name` | `TEXT` | Required, non-blank |
| `code` | `TEXT` | Required, non-blank, unique within organization (case-insensitive) |
| `address`, `phone` | `TEXT` | Optional |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Also declare `UNIQUE (organization_id, id)` to support organization-safe composite foreign keys.

#### `core.users`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required FK; users are organization-scoped |
| `username` | `TEXT` | Required, non-blank; unique case-insensitively per organization |
| `email` | `TEXT` | Optional; if present, unique case-insensitively per organization |
| `password_hash` | `TEXT` | Required modern password hash; never plaintext |
| `full_name` | `TEXT` | Required, non-blank |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |
| `last_login_at` | `TIMESTAMPTZ` | Optional |

Declare `UNIQUE (organization_id, id)`. Hash algorithm and parameters belong to the authentication implementation, not a database constraint. Never place password hashes or authentication secrets in audit payloads.

#### `core.roles`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required FK to organization |
| `name` | `TEXT` | Required, non-blank; unique case-insensitively within organization |
| `description` | `TEXT` | Optional |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Roles are organization-defined; role names are labels, not authorization logic. Declare `UNIQUE (organization_id, id)`.

#### `core.permissions`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `code` | `TEXT` | Required, unique stable key, e.g. `inventory.transaction.post` |
| `description` | `TEXT` | Required |

Permission rows are application capabilities seeded and versioned by migrations. They are not freely created by ordinary shop administrators.

#### `core.role_permissions`

| Column | Type | Constraints / purpose |
|---|---|---|
| `role_id` | `UUID` | Required FK to `core.roles` |
| `permission_id` | `UUID` | Required FK to `core.permissions` |

PK: `(role_id, permission_id)`. Removing a role-permission grant does not delete historical business records.

#### `core.user_shop_roles`

| Column | Type | Constraints / purpose |
|---|---|---|
| `organization_id` | `UUID` | Required, enables ownership-safe FKs |
| `user_id` | `UUID` | Required user FK in the same organization |
| `shop_id` | `UUID` | Required shop FK in the same organization |
| `role_id` | `UUID` | Required role FK in the same organization |
| `assigned_by` | `UUID` | Required user FK in the same organization |
| `assigned_at` | `TIMESTAMPTZ` | Required, default `now()` |

PK: `(user_id, shop_id, role_id)`. Composite FKs must ensure that user, shop, role, and assigner all share `organization_id`. Revoke access by deleting the assignment row, but audit that change.

### 5.2 `catalog` schema

#### `catalog.units`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `code` | `TEXT` | Required, unique stable code |
| `name` | `TEXT` | Required |
| `decimal_places` | `SMALLINT` | Required, check `0 <= value <= 3` while quantity scale is 3 |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |

Seed common units through migrations. A referenced unit cannot be deleted or have its code/meaning changed; add a new unit instead. `decimal_places` is a proposed validation aid, not a replacement for owner confirmation of fractional quantities.

#### `catalog.brands`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required FK to organization |
| `name` | `TEXT` | Required, non-blank |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Unique case-insensitive brand name within organization; declare `UNIQUE (organization_id, id)`.

#### `catalog.categories`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required FK to organization |
| `parent_category_id` | `UUID` | Nullable self-FK within organization |
| `name` | `TEXT` | Required, non-blank |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Unique category name per parent (with separate partial unique indexes for root and non-root categories). Reject self-parenting with a check; prevent longer cycles in the category service or a database trigger. Declare `UNIQUE (organization_id, id)`.

#### `catalog.products`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required FK to organization |
| `internal_reference` | `TEXT` | Required, non-blank; case-insensitive unique within organization |
| `designation` | `TEXT` | Required, non-blank |
| `brand_id` | `UUID` | Nullable, same-organization FK |
| `category_id` | `UUID` | Nullable, same-organization FK |
| `unit_id` | `UUID` | Required FK to `catalog.units` |
| `description` | `TEXT` | Optional |
| `minimum_stock` | `NUMERIC(18,3)` | Optional; if present, `>= 0` |
| `purchase_price` | `NUMERIC(18,3)` | Optional purchase cost |
| `sale_price` | `NUMERIC(18,3)` | Optional sale price HT |
| `sale_price_ttc` | `NUMERIC(18,3)` | Optional corresponding sale price TTC |
| `sale_tax_rate` | `NUMERIC(5,2)` | Optional TVA rate used to calculate/display the TTC price |
| `notes` | `TEXT` | Optional |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Enter catalog sale prices as HT. Calculate and retain the corresponding TTC price using the product's explicit TVA rate. Use `sale_price` for assujetti documents and `sale_price_ttc` for non-assujetti documents; existing products without `sale_price_ttc` fall back to `sale_price`. Keep both prices and the rate optional; constrain prices to non-negative values and the rate to 0–100. Declare `UNIQUE (organization_id, id)` for composite ownership FKs. No `quantity` or other editable current-stock field. Do not hard-delete a product referenced by a balance or ledger line. Product unit must not change after movements exist unless a reviewed conversion/history migration is designed.

#### `catalog.product_identifiers`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required, must match product and optional source brand |
| `product_id` | `UUID` | Required same-organization FK |
| `identifier_type` | `TEXT` | Required; check against `manufacturer`, `oem`, `aftermarket`, `barcode`, `supplier` |
| `identifier_value` | `TEXT` | Required, non-blank displayed value |
| `source_brand_id` | `UUID` | Optional same-organization FK; identifies the namespace/source brand |
| `is_primary` | `BOOLEAN` | Required, default `FALSE` |
| `created_at` | `TIMESTAMPTZ` | Required |

The product's `internal_reference` is its internal identifier and is stored only on `catalog.products`; do not duplicate it in this table. For non-OEM types, prevent duplicates across products using unique indexes on `(organization_id, identifier_type, lower(btrim(identifier_value)))` when `source_brand_id IS NULL`, and `(organization_id, identifier_type, source_brand_id, lower(btrim(identifier_value)))` when non-null. OEM references may legitimately identify more than one product, so scope their unique indexes to `(organization_id, product_id, lower(btrim(identifier_value)))`, including the source-brand ID when present. Add a partial unique index allowing at most one primary identifier per product/type. Index `product_id` for product detail lookups. Clarify supplier-reference lifecycle before using this type in V1; the table does not add a supplier module.

The identifier policy distinguishes OEM references, which may be shared across products, from other identifier types. The distinction is implemented by migration `0007_vehicle_fitments`.

#### `catalog.vehicles` and `catalog.product_vehicle_fitments` (implemented in migration 0007)

`catalog.vehicles` is an organization-scoped reusable vehicle-variant list. Its
fields capture make and model, generation/model/body codes, trim, engine code
and description, displacement, fuel type, power, and production-year range.
Case-insensitive identity uniqueness covers the normalized make/model and
variant/engine fields, with nullable values treated consistently. These fields
allow a compact list label such as “Renault Clio II 1.2 L” while retaining the
technical attributes for the detail view.

`catalog.product_vehicle_fitments` links an organization-owned product to one
reusable vehicle variant. It records an optional fitment-year range separately
from the vehicle's production years, optional source name, the original source
application text, internal notes, and an active/archive flag. Organization-
scoped composite foreign keys prevent cross-organization links. A product can
have one fitment row per vehicle variant; archive a row rather than deleting
it. The original source wording is retained as entered; it is not automatically
parsed or asserted to be authoritative.

The migration creates only empty tables and indexes. It does not import the
ABSEL workbook, create vehicle/product rows, infer engine specifications, or
grant rights to use third-party catalog data. Later imports should be previewed
and reconciled before insertion.

### 5.3 `inventory` schema

#### `inventory.storage_locations`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required, for ownership-safe FKs |
| `shop_id` | `UUID` | Required same-organization FK |
| `parent_location_id` | `UUID` | Nullable self-FK in same shop |
| `location_code` | `TEXT` | Required, non-blank, unique case-insensitively per shop |
| `name` | `TEXT` | Required, non-blank |
| `location_type` | `TEXT` | Required; check `area`, `shelf`, `bin`, `other` |
| `description` | `TEXT` | Optional |
| `is_active` | `BOOLEAN` | Required, default `TRUE` |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | Required |

Declare `UNIQUE (organization_id, shop_id, id)` for composite references. The parent must belong to the same shop; reject self-parenting. Detect longer hierarchy cycles in the service or a trigger. The exact allowed parent/child type combinations are not yet specified.

#### `inventory.stock_balances`

| Column | Type | Constraints / purpose |
|---|---|---|
| `organization_id` | `UUID` | Required, ownership scope |
| `shop_id` | `UUID` | Required |
| `product_id` | `UUID` | Required same-organization FK |
| `storage_location_id` | `UUID` | Required same-shop FK |
| `quantity` | `NUMERIC(18,3)` | Required, default `0`; scale provisional |
| `updated_at` | `TIMESTAMPTZ` | Required |

PK: `(shop_id, product_id, storage_location_id)`. Composite FKs ensure that shop and product belong to `organization_id`, and location belongs to `(organization_id, shop_id)`. Delete a zero balance only through a controlled maintenance/reconciliation operation; do not use cascades.

The first prototype rejects operations that would make a location balance negative, matching the existing repository's documented stock rule. A database check constraint and locked stock-writing service enforce this. This is a conservative prototype policy; any future permission to go negative requires explicit owner approval and a reviewed migration. Balances are a projection, not the historical source of truth.

#### `inventory.inventory_transactions`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required |
| `shop_id` | `UUID` | Required same-organization FK |
| `transaction_type` | `TEXT` | Required; check `initial_stock`, `receipt`, `issue`, `adjustment`, `transfer`, `reversal` |
| `status` | `TEXT` | Required; check `draft`, `posted`, `voided` |
| `reference_number` | `TEXT` | Optional; unique case-insensitively per shop when present |
| `reason` | `TEXT` | Optional text; requiredness by transaction type is a business rule |
| `created_by` | `UUID` | Required user in same organization |
| `posted_by` | `UUID` | Nullable user in same organization until posting |
| `transaction_date` | `TIMESTAMPTZ` | Required business occurrence time |
| `created_at` | `TIMESTAMPTZ` | Required |
| `posted_at` | `TIMESTAMPTZ` | Null until posted |
| `reversal_of_transaction_id` | `UUID` | Nullable FK to a transaction in same shop |

Declare `UNIQUE (organization_id, shop_id, id)` and a partial unique index on non-null reversal targets for rows where `status = 'posted'`, so a target cannot have multiple posted reversals. A check requires `posted_at` and `posted_by` exactly when status is `posted`; a `voided` draft cannot have either. Disallow self-reversal. Reversal must reference a posted transaction and create compensating lines; application/service validation or a posting trigger must ensure this.

Add a partial unique index on `(shop_id, lower(reference_number)) WHERE reference_number IS NOT NULL`. A transaction in `posted` state and its lines are immutable; corrections use a reversal or a new adjustment. Drafts may be edited and voided. Do not permit transition from `posted` to another status.

#### `inventory.inventory_transaction_lines`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required |
| `shop_id` | `UUID` | Required |
| `transaction_id` | `UUID` | Required same-organization/shop transaction FK |
| `line_number` | `INTEGER` | Required, `> 0`, unique within transaction |
| `product_id` | `UUID` | Required same-organization product FK |
| `source_location_id` | `UUID` | Nullable same-shop location FK |
| `destination_location_id` | `UUID` | Nullable same-shop location FK |
| `quantity` | `NUMERIC(18,3)` | Required, strictly `> 0` |
| `unit_id` | `UUID` | Required FK to shared unit |
| `notes` | `TEXT` | Optional |

Check at least one endpoint is non-null and, when both are non-null, source differs from destination. Both endpoints must belong to the transaction's shop. Require `unit_id` to match the product's canonical unit until unit conversion is explicitly designed. Composite FKs enforce organization/shop ownership where practical; cross-column transaction-type semantics are enforced by the posting service or trigger:

| Type | Required line direction |
|---|---|
| `initial_stock`, `receipt` | Destination only |
| `issue` | Source only |
| `transfer` | Source and destination |
| `adjustment` | Exactly one endpoint; destination adds, source removes |
| `reversal` | Endpoints are inverse to the reversed posted line |

#### `inventory.stocktaking_sessions`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required |
| `shop_id` | `UUID` | Required same-organization FK |
| `status` | `TEXT` | Required; check `in_progress`, `posted`, `cancelled` |
| `started_by` | `UUID` | Required user in same organization |
| `completed_by` | `UUID` | Nullable user in same organization |
| `started_at` | `TIMESTAMPTZ` | Required |
| `completed_at` | `TIMESTAMPTZ` | Nullable |
| `notes` | `TEXT` | Optional |
| `adjustment_transaction_id` | `UUID` | Nullable; unique FK to generated posted transaction |

Declare `UNIQUE (organization_id, shop_id, id)`. Posted requires completion fields and exactly one generated adjustment transaction; `in_progress` and `cancelled` do not. A cancelled or posted session cannot be reopened; corrections use another transaction/session.

#### `inventory.stocktaking_items`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required |
| `shop_id` | `UUID` | Required |
| `session_id` | `UUID` | Required same-shop session FK |
| `product_id` | `UUID` | Required same-organization product FK |
| `storage_location_id` | `UUID` | Required same-shop location FK |
| `expected_quantity` | `NUMERIC(18,3)` | Required snapshot captured when the item is opened |
| `counted_quantity` | `NUMERIC(18,3)` | Nullable until counted; if present, `>= 0` |
| `discrepancy` | `NUMERIC(18,3)` | Generated as `counted_quantity - expected_quantity`, null until counted |
| `notes` | `TEXT` | Optional |

Unique `(session_id, product_id, storage_location_id)`. Composite FKs enforce that product/location belong to the session organization/shop. Items become immutable after session posting. Do not silently overwrite expected quantity or balances with a count.

### 5.4 `system` schema

#### `system.audit_logs`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Nullable for system-wide events |
| `shop_id` | `UUID` | Nullable; if present must belong to organization |
| `user_id` | `UUID` | Nullable for system actions; otherwise same organization |
| `action` | `TEXT` | Required stable action code |
| `entity_type` | `TEXT` | Required bounded entity name |
| `entity_id` | `UUID` | Nullable for aggregate/system events |
| `occurred_at` | `TIMESTAMPTZ` | Required, default `now()` |
| `details` | `JSONB` | Required, default `{}`; sanitized non-secret context |

Append-only to the application role. Do not log passwords, password hashes, tokens, database credentials, or unrestricted request bodies. Retention and access policy require owner approval.

#### `system.system_settings`

| Column | Type | Constraints / purpose |
|---|---|---|
| `id` | `UUID` | PK |
| `organization_id` | `UUID` | Required |
| `shop_id` | `UUID` | Nullable; if present same-organization FK |
| `setting_key` | `TEXT` | Required, non-blank |
| `setting_value` | `JSONB` | Required; must not contain secrets |
| `updated_by` | `UUID` | Required same-organization user FK |
| `updated_at` | `TIMESTAMPTZ` | Required |

Partial unique indexes: `(organization_id, setting_key)` where `shop_id IS NULL`, and `(organization_id, shop_id, setting_key)` where `shop_id IS NOT NULL`. Restrict keys and value shapes in application configuration; do not treat JSON as an unvalidated arbitrary store.

`system.sync_outbox` is deliberately not included in V1. Adding an unused synchronization table would imply an unimplemented delivery and conflict model.

## 6. Ownership, isolation, and referential integrity

1. Organizations own shops, users, roles, products, brands, and categories.
2. A shop must belong to one organization. Locations, transactions, stocktakes, and balances are scoped to that shop.
3. Products are organization-wide so the same product identity can be stocked at more than one shop of that organization. This is a proposal, not a confirmed business rule.
4. Every organization-scoped reference should use composite unique keys and composite foreign keys, not only an application-side organization filter. For example, a transaction's `(organization_id, shop_id)` references the same pair on `core.shops`.
5. A line's product must belong to its transaction organization; source and destination locations must belong to its transaction shop. A balance must reference a product from the shop organization and a location from that shop.
6. API authorization must derive permitted shop IDs from `core.user_shop_roles`; client-supplied organization/shop IDs are not trusted. Apply authorization on every read and write.
7. PostgreSQL row-level security may be considered as defense in depth after connection-pooling and session-context behavior are designed and tested. It is not a substitute for application authorization or composite FKs.
8. Use least-privilege database roles: migration/owner role for migrations, runtime role for ordinary application operations, and a separate backup/restore role. The runtime role must not own schemas or have unrestricted DDL privileges.
9. Restrict destructive changes with `RESTRICT`; archive business entities. Retain posted transactions and audit records according to an approved retention policy.

## 7. Inventory posting and consistency rules

### 7.1 Atomic posting

One inventory operation is committed in one PostgreSQL transaction:

1. Authorize the user for the target shop and validate the transaction's lifecycle/type.
2. Insert or lock the draft header and its lines; validate product, unit, location, and quantity.
3. Lock affected balance rows in deterministic `(shop_id, product_id, location_id)` order. For missing balance rows, use an atomic insert/upsert pattern that cannot lose concurrent increments.
4. Calculate each signed effect from the line endpoints. A transfer has a negative source and equal positive destination effect; it must net to zero within the shop.
5. Enforce the owner-approved negative-stock policy using the locked current balance.
6. Apply all balance deltas, mark the header posted with `posted_by`/`posted_at`, and append audit data.
7. Commit. Any failure rolls back the header status, lines, balance changes, and related audit event together.

Do not expose a path that directly changes `stock_balances.quantity`. Ordinary posting should go through one application service; database permissions and, if needed, triggers should prevent bypassing the controlled path.

### 7.2 Ledger and balances

- Posted transaction lines are the immutable movement ledger.
- `stock_balances` is the current operational projection, updated in the same transaction that posts ledger lines.
- The balance for a product/shop is the sum of its location balances. No separate editable shop-total is stored.
- A reconciliation query groups posted lines into signed location deltas and compares them with `stock_balances`. Initial opening quantities must themselves be posted as `initial_stock` transactions so ledger-derived stock has a defined starting point.
- Define reconciliation treatment for reversals explicitly: a reversal is another posted event with exactly opposite effects, never an update/delete of the original.
- Provide an administrative reconciliation report identifying shop, product, location, ledger quantity, balance quantity, and difference. Repair through a reviewed adjustment transaction, not a silent balance overwrite.

### 7.3 Concurrency

Use row locks (`SELECT ... FOR UPDATE`) for existing affected balances, deterministic lock order to reduce deadlocks, and atomic upserts for absent balances. Retry only known transient serialization/deadlock failures with bounded retries and idempotency protection. Validate the approved negative-stock rule while locked. Tests must exercise concurrent receipt/issue and competing issues at the balance boundary using PostgreSQL, not SQLite.

## 8. Proposed constraints and indexes

Constraints and indexes listed in each table section are required proposal items. Additionally:

| Table | Index / constraint | Purpose |
|---|---|---|
| `core.shops` | Unique `(organization_id, lower(code))` | Shop lookup and code uniqueness |
| `core.users` | Unique `(organization_id, lower(username))`; partial unique `(organization_id, lower(email))` when non-null | Login lookup and duplicate prevention |
| `core.roles` | Unique `(organization_id, lower(name))` | Avoid duplicate role labels |
| `catalog.products` | Unique `(organization_id, lower(internal_reference))`; indexes on `(organization_id, lower(designation))`, `(organization_id, brand_id)`, `(organization_id, category_id)` as query plans justify | Reference and common filters |
| `catalog.categories` | Index `(organization_id, parent_category_id)` | Hierarchy traversal |
| `catalog.product_identifiers` | Partial uniqueness indexes: non-OEM by organization/type/source brand; OEM by organization/product/source brand; one primary per product/type | Preserve OEM cross-references while preventing duplicates on a product |
| `catalog.vehicles` | Unique normalized organization/vehicle-variant identity; index `(organization_id, lower(make), lower(model))` | Reuse variants and search makes/models |
| `catalog.product_vehicle_fitments` | Unique `(organization_id, product_id, vehicle_id)`; indexes by product and vehicle with active state | Prevent duplicate links and support product/vehicle detail lookups |
| `inventory.storage_locations` | Unique `(shop_id, lower(location_code))`; index `(shop_id, parent_location_id)` | Location lookup and hierarchy |
| `inventory.stock_balances` | PK `(shop_id, product_id, storage_location_id)`; secondary `(shop_id, product_id)` | Exact location and product/shop stock queries |
| `inventory.inventory_transactions` | Partial unique `(shop_id, lower(reference_number))`; index `(shop_id, transaction_date DESC, id)`; index `(organization_id, created_by)` | Reference uniqueness, history, user trace |
| `inventory.inventory_transaction_lines` | Unique `(transaction_id, line_number)`; indexes `(product_id, transaction_id)`, `(source_location_id)`, `(destination_location_id)` | Product/location movement history and FKs |
| `inventory.stocktaking_sessions` | Index `(shop_id, started_at DESC)` | Shop history |
| `inventory.stocktaking_items` | Unique `(session_id, product_id, storage_location_id)`; index `(product_id, storage_location_id)` | Prevent duplicate counts, product/location lookup |
| `system.audit_logs` | `(organization_id, occurred_at DESC)` and partial `(shop_id, occurred_at DESC)` | Scoped audit review |
| `system.system_settings` | Two partial unique indexes for org-level and shop-level keys | Correct nullable-scope uniqueness |

Do not add indexes automatically to every FK or speculative future query. Review actual PostgreSQL query plans and workload before adding search indexes such as trigram/full-text indexes. Referential columns that are frequently deleted/updated or joined should have indexes as required by measured usage.

## 9. Lifecycle and deletion policy

- Organizations and shops with dependent history are deactivated, not deleted.
- Products, brands, categories, units, and locations referenced by historical records are archived/deactivated; they are not hard-deleted.
- Users are deactivated when access is revoked. Historical actor references remain intact.
- Draft transactions may be edited or voided; posted transactions and lines are immutable.
- Posted transactions are corrected by a new compensating reversal/adjustment transaction.
- In-progress stocktakes may be cancelled; a posted stocktake is retained and cannot be reopened.
- Audit logs are append-only for the application role. Data retention/deletion obligations must be resolved before production.
- Foreign keys use `RESTRICT`; no cascade may erase inventory history.

## 10. Open business and architecture decisions

These are not to be silently decided by implementation.

1. **Negative stock:** The first prototype rejects operations below zero, matching the prior repository's documented behavior. Confirm whether this remains the long-term rule and whether any permissioned override should ever exist.
2. **Fractional quantities:** Which units allow fractions, at what precision, and are conversions needed? Confirm or replace `NUMERIC(18,3)` and `units.decimal_places`.
3. **Product ownership:** Is a product catalog shared across all shops of one organization, or can each shop maintain a separate catalog? Are catalogs shared across separate organizations ever needed?
4. **Identifier uniqueness:** OEM references may map to multiple products in the implemented schema. Confirm whether aftermarket/barcode values also need many-to-many behavior, whether `source_brand_id` is sufficient namespace context, and whether supplier references are needed despite no supplier module.
5. **Internal references:** Are they case-insensitive and unique per organization? Can they change after movement history exists?
6. **Brand/category scope:** Should they be organization-specific, globally shared, or imported from a future canonical catalog?
7. **Units and conversion:** May a product change its stock unit? Are package/box conversions required, or is one fixed base unit sufficient for V1?
8. **Adjustments and reason codes:** Which transaction types require a reason/reference? Is a controlled reason-code table required?
9. **Transfers:** Are cross-shop transfers in scope for the first single-shop release? If later supported, is a transfer one organization-wide event or paired shop transactions with in-transit stock?
10. **Posting authority:** Which permissions permit draft creation, posting, reversal, and stocktake approval? Is separation of preparation and approval required?
11. **Stocktaking:** Are counts blind (expected quantity hidden)? Can a session cover selected locations/products? How should movements occurring during a count be handled? Is a recount/approval workflow required?
12. **Transaction time:** Can users backdate transaction occurrence time? Is a separate effective date required?
13. **Reference numbering:** Are human-readable transaction numbers required, and must numbering be gapless? This proposal does not promise gapless numbers.
14. **Authentication uniqueness:** Can the same username/email exist in separate organizations? Is username or email the login identifier?
15. **Audit/retention:** What audit retention, export, privacy, and deletion rules apply?
16. **Shop access:** Are users always organization members, or can an external user be assigned across organizations?
17. **Local-first security:** What LAN authentication/session timeout, password policy, remote access, and backup encryption requirements apply?

## 11. Existing SQLite migration plan and risks

The existing SQLite database has since been inspected read-only; see the factual preflight in [MIGRATION_REPORT.md](./MIGRATION_REPORT.md). The source contains 239 products and 41 movement rows, as well as sales/purchasing/payment tables outside V1. No import has been performed. The source does not contain a product placement field, 207 products have no movement rows, and one product's current quantity disagrees with its latest movement snapshot. These facts prevent a safe automatic import until the decisions in the report are approved.

Before any import:

1. Confirm which byte-identical legacy database copy is authoritative and identify its application version with the owner. Never modify the original.
2. Make a separate, verified backup copy; preserve the original file and record its hash and provenance.
3. Inspect the schema and application workflows read-only. Record source tables, columns, indexes, constraints, row counts, and SQLite version.
4. Profile duplicate/blank references, brand variants, location formats, nulls, invalid or negative quantities, and numeric precision. Produce a report before assigning records.
5. Agree on mapping for reference, designation, brand, placement, quantity, and any discovered fields. A placement string may need manual splitting into a location hierarchy; do not guess.
6. Map legacy records to stable UUIDs and preserve legacy primary keys in a migration mapping table/report. Resolve duplicate products/identifiers explicitly.
7. Import into a new isolated PostgreSQL database using a repeatable, versioned script. Use deterministic mappings or an import-key table so reruns are idempotent.
8. Convert each accepted opening quantity into an `initial_stock` transaction and matching balance in the same import transaction. Do not populate balances alone.
9. Quarantine or report unrecognized and ambiguous rows; never silently discard them. Provide row-level error reasons and a manual-resolution workflow.
10. Compare source/destination row counts, product/identifier counts, location mappings, and per-product/per-location quantities. Run ledger-to-balance reconciliation.
11. Test import repeatability, rollback/recovery, and restoration from backup before production cutover.

Risks include ambiguous reference uniqueness, inconsistent brand spellings, quantities stored as text or float-like values, duplicated placement labels, absent transaction history, and the impossibility of reconstructing historical movements from a current-quantity-only SQLite table.

## 12. Migration, testing, and review gates

### Schema change process

- Implement schema changes only through Alembic migrations after design approval.
- Keep each migration forward-only and reviewed; backup production data and test restore before production upgrades.
- Never recreate or drop the production database as an application update strategy.
- Seed permission codes and units with versioned, idempotent migration logic.
- Document any PostgreSQL version-specific feature before adopting it.

### Phase 2 database tests

Run automated tests against PostgreSQL for:

- Required fields, checks, unique constraints, invalid FKs, and delete restrictions.
- Composite organization/shop ownership constraints, including cross-organization and cross-shop references.
- Identifier duplicate rules with and without a source brand.
- Draft/post/void lifecycle; rejection of edits/deletes after posting; reversal behavior.
- Atomic receipt, issue, transfer, adjustment, rollback on failure, and ledger/balance reconciliation.
- Concurrent updates to existing and initially absent balance rows, including issue contention under the approved negative-stock policy.
- Stocktake snapshot/count/post behavior and emitted adjustment transaction.
- User/shop role authorization for all shop-scoped operations.
- Migration repeatability, duplicate/invalid source rows, quantity reconciliation, backup, restore, and restored-data validation.

SQLite is not an acceptable substitute for PostgreSQL tests of row locking, `NUMERIC`, partial indexes, composite constraints, or transaction isolation.

### Approval gate

This baseline design is extended by the versioned schema in `backend/alembic`.
The vehicle-fitment extension is implemented by `0007_vehicle_fitments`.
Existing SQLite inspection and migration mapping remain a separate required
activity before Phase 3.
