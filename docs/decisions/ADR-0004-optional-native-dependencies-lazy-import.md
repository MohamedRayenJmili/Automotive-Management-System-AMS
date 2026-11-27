# ADR-0004 — Optional native-dependency libraries are imported lazily

**Status:** accepted (Phase 0)

## Context

In the old v2 workspace, `services/pdf_generator.py` did
`from weasyprint import HTML, CSS` at module top. WeasyPrint needs GTK native
libraries (`libgobject-2.0-0`) that are not present on a bare Windows PC, so the
**entire API failed to import** — not just PDF generation.

## Decision

- Libraries with OS-native requirements (WeasyPrint and anything similar) are
  imported **inside the function that uses them**, inside `try/except`, returning
  a clear "PDF generation unavailable on this machine" error when missing.
- The application must import, boot, and serve all non-PDF endpoints on a bare
  Windows PC with only pip packages installed.
- A Phase-1 smoke test imports `app.main` with the heavy library blocked to prove
  this.

## Consequences

- A missing native lib degrades one feature instead of killing the app.
- Packaging (Phase 6) must bundle or document the native dependency for PDFs.
