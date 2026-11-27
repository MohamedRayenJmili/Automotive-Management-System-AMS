# src-tauri/

Tauri v2 + Rust desktop shell. **Empty by design in Phase 0** — built in Phase 6
per [../docs/roadmap.md](../docs/roadmap.md).

Requirements when it lands: Rust entrypoint must compile on Windows (verify with
`cargo build`, do not assume), launch the Python backend as a sidecar bound to
127.0.0.1, keep the data dir outside the install folder, and leave updater
key/signature setup to Phase 7.
