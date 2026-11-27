# ADR-0003 — Timezone-aware UTC datetimes

**Status:** accepted (Phase 0)

## Context

The old v2 models used `datetime.utcnow` (naive). Current SQLModel/SQLAlchemy
rejects naive datetimes on insert ("Datetime values must have timezone
information"), which crashed application startup while seeding the `societe`
row — the backend could not boot at all.

## Decision

- Every `datetime` field uses
  `Field(default_factory=lambda: datetime.now(timezone.utc))`.
- Application code always works in tz-aware UTC; conversion to local time happens
  only at the UI edge.
- `datetime.utcnow()` and `datetime.now()` without tz are banned (ruff rule or
  code review will catch them).

## Consequences

- Startup seeding and all inserts work with current SQLAlchemy.
- Audit timestamps are unambiguous across machines and DST changes.
