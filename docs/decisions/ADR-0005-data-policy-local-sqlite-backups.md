# ADR-0005 — Data policy: local SQLite, tested backups, nothing shop-related in git

**Status:** superseded by ADR-0007 for AMS V1 persistence

## Context

The shop's invoices, customers and inventory are the business's legal records. They
must live on the shop PC, survive reinstalls, and never leak into a public repo or
a release artifact.

## Decision

- SQLite file under an explicit, absolute data dir (default `backend/data/`,
  overridable via `GESTIPIECES_DATA_DIR`); foreign keys ON; WAL mode.
- API binds loopback (`127.0.0.1`) by default.
- Backups go to a separate `backups/` dir via the SQLite online backup API; a
  restore-to-clean-folder test is mandatory before live use (Phase 2 exit check).
- `.gitignore` excludes `*.db`, `.env`, backups, exports, imports; releases are
  audited to contain no data or secrets.
- Upgrades must never overwrite the data dir — the installer uses a persistent
  data location outside the program folder (Phase 6).

## Consequences

- The shop works offline; the owner is responsible for keeping tested backups —
  this is stated in the UI/docs as an operating rule, not just code.
