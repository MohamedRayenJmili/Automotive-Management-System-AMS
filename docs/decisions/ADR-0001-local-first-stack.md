# ADR-0001 — Local-first stack

**Status:** superseded by ADR-0007 for AMS V1 persistence

## Context

The shop must run on a single Windows PC without paid cloud services. The old v2
plan aimed at Tauri + Supabase; inspection showed Supabase was never needed and
added a failure surface. A car-parts shop needs reliability over features.

## Decision

- **Backend:** Python 3.11+ / FastAPI / SQLModel / SQLite. Single local process.
- **Frontend:** React + TypeScript + Vite + Tailwind (Phase 4).
- **Desktop shell:** Tauri v2 + Rust, only in Phase 6.
- **Distribution:** source + release installers on GitHub; SQLite stays on the shop PC.
- **OS target:** Windows 10/11. Locales: fr and ar (RTL), currency TND.

## Consequences

- Normal operation needs no internet and no paid service.
- The Tauri shell is deliberately last: packaging an unverified app wastes effort.
- SQL Server Express remains a documented *future* option, adopted only with a
  measured need (see roadmap non-goals).
