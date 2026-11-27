# frontend/

React + TypeScript + Vite + Tailwind UI. **Empty by design in Phase 0** — built in
Phase 4 per [../docs/roadmap.md](../docs/roadmap.md).

Expectations when it lands: axios client with `baseURL: "/api"` (see ADR-0002 — the
backend serves `/api/...` exactly once), Vite dev proxy `/api` → `http://127.0.0.1:8000`,
i18next fr/ar with RTL and TND formatting, production build in `dist/` served by the
FastAPI backend.
