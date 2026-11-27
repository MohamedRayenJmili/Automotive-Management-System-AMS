# GestiPieces v3

Local-first management software for a car-parts shop (Tunisia). Windows desktop
application: React/TypeScript UI, a local Python (FastAPI) API, an SQLite database
on the shop PC, and an optional Tauri desktop shell. No paid cloud service is
required for normal operation.

**Status: Phase 0** — repository, documents and plan only. Code is added layer by
layer (backend → database → frontend → desktop shell → releases) following
[docs/roadmap.md](docs/roadmap.md).

## Repository layout

| Path | Layer | Built in |
|------|-------|----------|
| [backend/](backend/) | FastAPI + SQLModel + SQLite API | Phases 1–3 |
| [frontend/](frontend/) | React + TypeScript + Vite + Tailwind UI | Phase 4 |
| [src-tauri/](src-tauri/) | Tauri v2 desktop shell (Rust) | Phase 6 |
| [scripts/](scripts/) | Setup / backup / maintenance scripts (PowerShell) | Phase 1+ |
| [.github/workflows/](.github/workflows/) | CI and release automation | Phases 1 and 7 |
| [docs/](docs/) | Architecture, roadmap, dev guide, decision records | Now (Phase 0) |

## Key principles

- **Local-first:** the shop PC is the system of record (SQLite). Git/GitHub is for
  source code and release installers only — never for customer, invoice or
  inventory data.
- **Truthful readiness:** a module existing in source does not mean the workflow is
  verified. Every roadmap phase has an exit check that must pass before the next
  phase starts.
- **Conventions over memory:** the rules that prevent the bugs found in the old v2
  workspace (double `/api` prefix, naive datetimes, hard imports of native-dependency
  libraries, relative DB paths) are written down in
  [docs/architecture.md](docs/architecture.md) and the ADRs under
  [docs/decisions/](docs/decisions/). Follow them; do not re-derive them.

## Documentation

- [Architecture & coding conventions](docs/architecture.md)
- [Phased roadmap](docs/roadmap.md)
- [Development workflow & environment variables](docs/development.md)
- [Decision records (ADRs)](docs/decisions/)

## Quick start

Not runnable yet — Phase 1 makes it runnable. See
[docs/roadmap.md](docs/roadmap.md) and [docs/development.md](docs/development.md)
for the target commands.
