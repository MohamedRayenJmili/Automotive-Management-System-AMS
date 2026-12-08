# ADR-0007 — PostgreSQL as the AMS V1 database

**Status:** proposed

## Context

The repository originally used SQLite as the initial local deployment target,
including an accepted ADR and empty backend placeholder. The master AMS
specification identifies PostgreSQL as the proposed relational foundation and
requires composite referential integrity, transactional inventory posting,
concurrent updates, and a design that can grow to multiple organizations and
shops.

## Decision

- PostgreSQL is the Phase 2 database target for the AMS V1 rebuild.
- SQLAlchemy 2.x and Alembic provide the model and migration foundation.
- The initial deployment is still local-first: PostgreSQL runs on the shop server
  and is not exposed to the public internet.
- SQLite remains only a migration source for existing GestiPieces data. It is not
  the destination database for this rebuild.
- This decision supersedes the SQLite persistence portions of ADR-0001 and
  ADR-0005 for AMS V1.

## Consequences

- Development uses PostgreSQL locally through Docker or an installed server.
- Database tests run against PostgreSQL, not SQLite.
- Existing SQLite migration work requires a separate, repeatable PostgreSQL import
  plan and must never modify the source database.
