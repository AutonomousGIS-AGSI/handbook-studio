# Handbook Studio

Project page for *Toward Self-Growing Data Retrieval in Autonomous GIS: A Framework for Geospatial Data Source Onboarding*.

- Project page: https://autonomousgis-agsi.github.io/handbook-studio/
- Handbook Studio: https://www.gis-coscientist.online/handbook-studio
- Source code: https://github.com/Teakinboyewa/GIS-co-scientist

## Retrieval sessions

`sessions/` holds the full record of the 87 evaluation sessions (with and without a handbook), listed at `sessions/index.html`. Each session opens at `<site>/<session id>`, the same address pattern as the live site: there is no folder per session, GitHub Pages serves `404.html` (made by `tools/make_session_pages.py`) for that address, and it opens the session from `sessions/studio/`,, a read-only snapshot of the real Handbook Studio interface: `snapshot-shim.js` answers its server requests from `sessions/data/` (built by `tools/build_sessions.py`) and `sessions/studio/previews/` (built by `tools/build_studio_snapshot.py`, which runs the app's own output-preview code over the saved outputs). Both scripts remove credentials and local paths before writing.
