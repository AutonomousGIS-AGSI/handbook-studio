"""Give every session the same address as on the live site: <site>/<session id>.

    python tools/make_session_pages.py

Writes <id>/index.html for each session in sessions/data/: a copy of the
Studio snapshot page (sessions/studio/index.html) with the session id fixed
and a <base> pointing at sessions/studio/, so it loads the same scripts,
data and previews without copying them. Run after build_studio_snapshot.py.
"""
from __future__ import annotations

import re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
STUDIO = SITE / "sessions" / "studio" / "index.html"
ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def main() -> None:
    page = STUDIO.read_text(encoding="utf-8")
    ids = sorted(p.stem for p in (SITE / "sessions" / "data").glob("*.json") if ID_RE.match(p.stem))

    # Remove pages for sessions that are no longer published.
    for folder in SITE.iterdir():
        if folder.is_dir() and ID_RE.match(folder.name) and folder.name not in ids:
            for f in folder.iterdir():
                f.unlink()
            folder.rmdir()

    for sid in ids:
        head = (f'<head>\n    <base href="../sessions/studio/">\n'
                f'    <script>window.__SNAPSHOT_ID__ = "{sid}";</script>')
        html = page.replace("<head>", head, 1)
        if html == page:
            raise SystemExit("sessions/studio/index.html has no <head> tag")
        out = SITE / sid / "index.html"
        out.parent.mkdir(exist_ok=True)
        out.write_text(html, encoding="utf-8")
    print(f"{len(ids)} session pages")


if __name__ == "__main__":
    main()
