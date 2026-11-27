# .github/workflows/

CI and release automation. **Empty by design in Phase 0.**

Planned (see [../../docs/roadmap.md](../../docs/roadmap.md)):

- Phase 1: `ci.yml` — ruff + pytest on the backend, on every push.
- Phase 7: `release.yml` — Windows build, installer + release assets (audited: no
  secrets, no database files), updater signing.
