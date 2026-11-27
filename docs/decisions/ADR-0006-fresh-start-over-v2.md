# ADR-0006 — Fresh start; v2 workspace kept untouched as reference

**Status:** accepted (Phase 0)

## Context

The v2 workspace (`gp2/gestipieces-v2`) accumulated ad-hoc fix scripts and is in a
state where the backend cannot boot and routes are mis-prefixed. Rewriting it in
place produced tangled history.

## Decision

- Start a **new repository** (`gestipieces-v3`) with docs and plan first, then
  backend → DB → frontend → shell → releases, one phase at a time.
- Keep the old `gp2` workspace untouched: it is the source for the v1 database
  (`gp2/gestipieces.db`) that Phase 2 migrates from, and a reference for domain
  logic.
- Port ideas from v2 only through the conventions in
  [../architecture.md](../architecture.md) — never by copying files wholesale.

## Consequences

- Clean git history from day one; no leftover fix scripts.
- The v1 data remains available for a tested migration in Phase 2.
