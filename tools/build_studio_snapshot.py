"""Build the read-only Handbook Studio snapshot in sessions/studio/.

Run from the GIS-co-scientist folder with the app's Python, after
build_sessions.py (it reuses sessions/data/<id>.json):

    python handbook-studio/tools/build_studio_snapshot.py \
        --sessions Data_retrieval_skill_project/Handbook_Studio_Sessions/71fd3c1337847b51 \
        --outputs Data_retrieval_skill_project/Handbook_Studio_outputs_small.zip

1. Copies the real Studio front end (WebUI/index.html, styles, scripts, map)
   into sessions/studio/, adds snapshot-shim.js and opens the session from
   ?id=<session id> in the same read-only view as a /handbook-studio/shared
   link. view_router.js is left out: on GitHub Pages it would rewrite the URL
   to a path that does not exist.
2. Asks the app's own output-preview endpoint (Flask test client) for every
   output file the sessions reference -- the preview, the attribute table,
   rendered raster pixels and raw images -- against the saved outputs, and
   stores each answer under sessions/studio/previews/<id>/ with a manifest the
   shim reads. Small outputs are also kept so Download works.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
OUT = SITE / "sessions" / "studio"
DATA = SITE / "sessions" / "data"
OWNER = "71fd3c1337847b51"           # the store folder the sessions were saved under
FRONT_END = ["styles.css", "features.js", "script.js", "handbook_generator_ui.js",
             "experiment2_mode.js", "handbook_studio_mode.js", "map.html"]
ICONS = ["comment-plus.svg", "folder-plus.svg", "gibd_logo.png",
         "GIS-Coscientist_logo.png", "Info-icon.svg"]
MAX_DOWNLOAD = 2 * 1024 * 1024       # outputs up to this size are kept for Download
MANUAL = "https://autonomousgis-agsi.github.io/AGSI/user_manual"


def copy_front_end(webui: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in FRONT_END:
        shutil.copy2(webui / name, OUT / name)
    (OUT / "icon").mkdir(exist_ok=True)
    for name in ICONS:
        if (webui / "icon" / name).exists():
            shutil.copy2(webui / "icon" / name, OUT / "icon" / name)

    html = (webui / "index.html").read_text(encoding="utf-8")
    html = re.sub(r'\s*<script src="view_router\.js"></script>', "", html)
    # The app serves every page from its root; the snapshot lives in a subfolder.
    html = re.sub(r'\s*<base href="/">', "", html)
    html = html.replace('href="user_manual.html"', f'href="{MANUAL}" target="_blank" rel="noopener"')
    html = html.replace('href="user_manual_future.html"', f'href="{MANUAL}" target="_blank" rel="noopener"')
    # The shim must patch fetch before any app script runs.
    html = html.replace('<script src="features.js"></script>',
                        '<script src="snapshot-shim.js"></script>\n    <script src="features.js"></script>', 1)
    html = html.replace("</body>", '    <script src="snapshot-boot.js"></script>\n</body>', 1)
    if "snapshot-shim.js" not in html or "snapshot-boot.js" not in html:
        raise SystemExit("index.html layout changed: could not insert the snapshot scripts")
    (OUT / "index.html").write_text(html, encoding="utf-8")


# Retrieved files can carry the request URLs that produced them, credentials
# included (a FIRMS MAP_KEY sits in the URL path). Keys are overwritten with a
# same-length marker so binary formats such as GeoPackage stay valid.
KEY_PATTERNS = [
    re.compile(rb"(?<=/api/area/csv/)[0-9a-fA-F]{8,32}"),
    re.compile(rb"(?<=/api/country/csv/)[0-9a-fA-F]{8,32}"),
    re.compile(rb"(?<=/api/data_availability/csv/)[0-9a-fA-F]{8,32}"),
    re.compile(rb"(?<=/api/kml_fire_footprints/)[0-9a-fA-F]{8,32}"),
    re.compile(rb"(?i)(?<=map_key=)[0-9a-f]{32}"),
    re.compile(rb"(?i)(?<=MAP_KEY\": \")[0-9a-f]{32}"),
    re.compile(rb"(?i)(?<=api_key=)[A-Za-z0-9_\-]{16,}"),
    re.compile(rb"(?i)(?<=apikey=)[A-Za-z0-9_\-]{16,}"),
    re.compile(rb"(?i)(?<=access_token=)[A-Za-z0-9_\-.]{16,}"),
    re.compile(rb"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(rb"AIza[0-9A-Za-z_\-]{30,}"),
]
# Local paths, only in files that are text (a length change would corrupt binaries).
PATH_PATTERNS = [
    (re.compile(r"C:(?:\\+|/)Users(?:\\+|/)[^\\/\"'\s]+"), "~"),
    (re.compile(r"/Users/[a-z][a-z0-9._-]+"), "~"),
    (re.compile(r"/home/[a-z][a-z0-9._-]+"), "~"),
]


def sanitize(root: Path) -> int:
    changed = 0
    known = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        data = path.read_bytes()
        new = data
        for pattern in KEY_PATTERNS:
            for m in pattern.finditer(new):
                known.add(m.group(0))
            new = pattern.sub(lambda m: b"X" * len(m.group(0)), new)
        for key in known:                    # the same key elsewhere in the file
            new = new.replace(key, b"X" * len(key))
        try:
            text = new.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        if text is not None:
            for pattern, repl in PATH_PATTERNS:
                text = pattern.sub(repl, text)
            new = text.encode("utf-8")
        if new != data:
            path.write_bytes(new)
            changed += 1
    # Second pass: keys first seen in a later file.
    for path in root.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            new = data
            for key in known:
                new = new.replace(key, b"X" * len(key))
            if new != data:
                path.write_bytes(new)
                changed += 1
    return changed


def file_refs(obj, found):
    """Every {name, artifact_ref, size_bytes} output entry anywhere in a session."""
    if isinstance(obj, dict):
        if obj.get("artifact_ref") or (obj.get("name") and "size_bytes" in obj):
            found.append({"ref": str(obj.get("artifact_ref") or "").replace("\\", "/"),
                          "name": obj.get("name") or "", "size": obj.get("size_bytes")})
        for v in obj.values():
            file_refs(v, found)
    elif isinstance(obj, list):
        for v in obj:
            file_refs(v, found)
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--webui", default="WebUI")
    ap.add_argument("--sessions", required=True, help="folder of the original session JSON files")
    ap.add_argument("--outputs", required=True, help="zip of the sessions' output folders")
    args = ap.parse_args()

    copy_front_end(Path(args.webui))
    ids = sorted(p.stem for p in DATA.glob("*.json") if p.stem != "index")

    tmp = Path(tempfile.mkdtemp(prefix="hbs_snapshot_"))
    try:
        store_dir = tmp / "store" / OWNER
        store_dir.mkdir(parents=True)
        for sid in ids:
            s = json.loads((Path(args.sessions) / f"{sid}.json").read_text(encoding="utf-8"))
            s["public"] = True
            (store_dir / f"{sid}.json").write_text(json.dumps(s), encoding="utf-8")
        out_root = tmp / "out"
        with zipfile.ZipFile(args.outputs) as zf:
            wanted = {sid[:12] for sid in ids}
            for member in zf.namelist():
                parts = member.split("/")
                if len(parts) > 2 and parts[1] in wanted and not member.endswith("/"):
                    zf.extract(member, out_root)

        sys.path.insert(0, str(Path.cwd()))
        from WebUI import handbook_studio_store as store
        from WebUI import handbook_studio_runner as runner
        store.STORE_ROOT = str(tmp / "store")
        runner.OUTPUT_ROOT = str(out_root)
        runner.LEGACY_OUTPUT_ROOT = str(tmp / "legacy")
        from WebUI.app import app
        client = app.test_client()

        prev_root = OUT / "previews"
        if prev_root.exists():
            shutil.rmtree(prev_root)
        totals = {"json": 0, "binary": 0, "missing": 0}
        for sid in ids:
            session = json.loads((DATA / f"{sid}.json").read_text(encoding="utf-8"))
            seen, manifest = set(), {}
            folder = prev_root / sid
            for f in file_refs(session, []):
                ident = f["ref"] or f"name:{f['name']}:{f['size'] if f['size'] is not None else -1}"
                if ident in seen:
                    continue
                seen.add(ident)
                base = (f"?ref={f['ref']}" if f["ref"]
                        else f"?name={f['name']}&size={f['size'] if f['size'] is not None else -1}")
                url = f"/api/handbook-studio-sessions/{sid}/output-preview"
                resp = client.get(url, query_string=base[1:])
                entry = {"preview": None}
                body = resp.get_json(silent=True) or {}
                key = hashlib.sha1(ident.encode()).hexdigest()[:16]
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"{key}.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
                entry["preview"] = {"file": f"{key}.json", "status": resp.status_code}
                totals["json" if resp.status_code == 200 else "missing"] += 1
                if resp.status_code == 200:
                    preview = body.get("preview") or {}
                    ref = preview.get("artifact_ref") or f["ref"]
                    q = f"ref={ref}"
                    kind = preview.get("kind")
                    modes = []
                    if kind in ("image", "pdf"):
                        modes.append(("raw", ".bin"))
                    if kind == "raster" and preview.get("has_pixels"):
                        modes.append(("pixels", ".png"))
                    if kind in ("geojson", "raster", "csv"):
                        modes.append(("attributes", ".json"))
                    if (preview.get("size_bytes") or 0) <= MAX_DOWNLOAD:
                        modes.append(("download", ".bin"))
                    for mode, ext in modes:
                        r = client.get(url, query_string=f"{q}&{mode}=1")
                        if r.status_code != 200 and mode != "attributes":
                            continue
                        name = f"{key}.{mode}{ext}"
                        (folder / name).write_bytes(r.data)
                        entry[mode] = {"file": name, "status": r.status_code,
                                       "type": r.headers.get("Content-Type", "")}
                        totals["binary"] += 1
                manifest[ident] = entry
                if f["ref"] and f["name"]:
                    manifest.setdefault(f"name:{f['name']}:{f['size'] if f['size'] is not None else -1}", entry)
            if manifest:
                (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        redacted = sanitize(prev_root)
        size = sum(p.stat().st_size for p in prev_root.rglob("*") if p.is_file()) if prev_root.exists() else 0
        print(json.dumps({**totals, "files_redacted": redacted, "previews_mb": round(size / 1e6, 1)}))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
