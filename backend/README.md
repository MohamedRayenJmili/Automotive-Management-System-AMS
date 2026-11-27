# backend/

FastAPI + SQLModel + SQLite API. **Empty by design in Phase 0** — implemented in
Phases 1–3 per [../docs/roadmap.md](../docs/roadmap.md).

Phase 1 lands here: `pyproject.toml`, `app/` (core, models, api, main), `tests/`,
`.env.example`. Follow the conventions in
[../docs/architecture.md](../docs/architecture.md) — especially C1 (single `/api`
prefix ownership), C2 (tz-aware UTC), C3 (lazy native imports), C4 (absolute env
paths), C6 (startup seed), C7 (smoke tests).
