# ADR-0002 — Single ownership of the `/api` prefix

**Status:** accepted (Phase 0)

## Context

In the old v2 workspace, every router declared `prefix="/api/produits"` **and** the
aggregate router was mounted with another `prefix="/api"`, producing real routes at
`/api/api/produits` while the frontend called `/api/produits` — every API call
returned 404, and even `/api/health` was shadowed.

## Decision

- Router files declare only the resource prefix: `APIRouter(prefix="/produits")`.
- The aggregate router is mounted **exactly once**, in `app/main.py`:
  `app.include_router(api_router, prefix="/api")`.
- A smoke test asserts no registered route path starts with `/api/api`.

## Consequences

- One place controls the prefix; frontend (`baseURL: "/api"`) and backend can
  never drift apart silently.
- Changing the API root later touches exactly one line plus tests.
