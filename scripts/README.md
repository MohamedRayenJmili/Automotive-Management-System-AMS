# scripts/

PowerShell / Python maintenance scripts. **Empty by design in Phase 0.**

Planned (see [../docs/roadmap.md](../docs/roadmap.md)):

- Phase 1: `setup-dev.ps1` (create `.venv`, install backend deps, write `backend/.env` only if absent)
- Phase 2: `backup.ps1` / backup helper + `migrate_v1_to_v3.py` (v1 DB → v3, tested on a copy only)
