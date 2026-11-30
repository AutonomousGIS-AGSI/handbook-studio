"""Let every session open at the same address as on the live site: <site>/<session id>.

    python tools/make_session_pages.py

GitHub Pages serves 404.html for any path that has no file, without changing
the address. This writes 404.html as a copy of the Studio snapshot page
(sessions/studio/index.html) that takes the session id from the address and
points <base> at sessions/studio/, so it loads the same scripts, data and
previews. Any other unknown address goes to the project page.
Run after build_studio_snapshot.py.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
STUDIO = SITE / "sessions" / "studio" / "index.html"
ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

# Runs first in <head>: find the session id in the address and set <base> to the
# snapshot folder, relative to the site root (the part of the path before the id).
HEAD = r"""<head>
    <script>
    (function () {
        var parts = location.pathname.split('/');
        var i = -1;
        for (var k = 0; k < parts.length; k++) {
            if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(parts[k])) { i = k; break; }
        }
        if (i < 0) {
            // Not a session address: go to the project page.
            var root = location.hostname.endsWith('github.io') ? '/' + (parts[1] || '') + '/' : '/';
            location.replace(root.replace(/\/+$/, '/'));
            return;
        }
        window.__SNAPSHOT_ID__ = parts[i];
        document.write('<base href="' + parts.slice(0, i).join('/') + '/sessions/studio/">');
    })();
    </script>
"""


def main() -> None:
    page = STUDIO.read_text(encoding="utf-8")
    if "<head>" not in page:
        raise SystemExit("sessions/studio/index.html has no <head> tag")
    (SITE / "404.html").write_text(page.replace("<head>", HEAD, 1), encoding="utf-8")

    # Earlier versions wrote one <id>/ folder per session; remove them.
    removed = 0
    for folder in SITE.iterdir():
        if folder.is_dir() and ID_RE.match(folder.name):
            shutil.rmtree(folder)
            removed += 1
    print(f"wrote 404.html; removed {removed} session folders")


if __name__ == "__main__":
    main()
