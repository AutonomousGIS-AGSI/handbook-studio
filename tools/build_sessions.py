"""Build the static session pages' data from Handbook Studio session records.

    python tools/build_sessions.py <sessions_dir> <session_ids.txt> [<outputs.zip>]

<sessions_dir>    folder of Handbook Studio session JSON files (<id>.json)
<session_ids.txt> lines "G1 id id ...": G1/G2 = without handbook, G3 = with handbook
<outputs.zip>     optional zip of run outputs (<owner>/<id[:12]>/test_xxx/<file>);
                  image outputs become previews on the session page

Writes sessions/data/<id>.json (one per session), sessions/data/index.json
(the list) and sessions/outputs/<id>/<image>.jpg. Local paths are shortened
and the result is checked for credentials before anything is written.
"""
from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sessions"

# Sessions shown in the paper's figures ("Full session" links), by task text.
FEATURED = [
    ("NASA FIRMS", "Sydney"),
    ("Element84 Earth Search", "Salem, Oregon"),
    ("Microsoft Planetary Computer", "Everglades"),
    ("USGS Landsat Collection 2", "South Lake Tahoe"),
    ("USGS National Map / 3DEP", "Mount Rainier"),
    ("FEMA National Flood Hazard Layer", "Cape Coral"),
    ("HydroSHEDS", "Lagos"),
    ("WorldPop", "Congo"),
    ("USGS PAD-US", "Boulder"),
    ("CDC PLACES", "Illinois"),
    ("OpenStreetMap Overpass API", "Portland"),
    ("USGS Earthquake Faults and Folds", "Salt Lake City"),
]

MECHANISMS = {
    "rest": "REST API", "stac": "STAC catalog", "ogc": "OGC service",
    "http_file": "HTTP file download", "bulk": "HTTP file download",
    "arcgis_featureserver": "ArcGIS FeatureServer",
}
# Sources listed in the paper's Table 3 under each mechanism (the session's own
# label can differ, e.g. FEMA NFHL tasks run through its REST endpoint).
SOURCE_MECHANISM = [
    ("NASA FIRMS", "rest"), ("OpenStreetMap", "rest"), ("CDC PLACES", "rest"),
    ("Earth Search", "stac"), ("Planetary Computer", "stac"), ("Landsat", "stac"),
    ("FEMA", "ogc"), ("Hydrography", "ogc"), ("3DEP", "ogc"),
    ("HydroSHEDS", "http_file"), ("Natural", "http_file"), ("WorldPop", "http_file"),
    ("Shoreline", "arcgis_featureserver"), ("Faults", "arcgis_featureserver"),
    ("PAD-US", "arcgis_featureserver"),
]

PATH_RULES = [
    (re.compile(r"C:\\\\Users\\\\[^\\\\\"]+\\\\AppData\\\\Local\\\\gis-co-scientist\\\\outputs\\\\[0-9a-f]+\\\\"), r"outputs\\\\"),
    (re.compile(r"C:\\Users\\[^\\\"\n]+\\AppData\\Local\\gis-co-scientist\\outputs\\[0-9a-f]+\\"), r"outputs\\"),
    (re.compile(r"C:\\\\Users\\\\[^\\\\\"]+"), "~"),
    (re.compile(r"C:\\Users\\[^\\\"\n]+"), "~"),
    (re.compile(r"/Users/[a-z][a-z0-9._-]+"), "~"),
    (re.compile(r"/home/[a-z][a-z0-9._-]+"), "~"),
]
SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"pk\.eyJ[A-Za-z0-9_\-.]{20,}"),
    re.compile(r"/api/(?:area|country)/csv/(?!\[REDACTED\]|\{)[0-9a-f]{32}/"),
    re.compile(r"(?i)map_key\s*=\s*[\"'][0-9a-f]{32}[\"']"),
]
IMAGE_EXT = (".png", ".jpg", ".jpeg")


def mechanism_of(session: dict) -> str:
    name = session.get("source_name", "")
    for needle, mech in SOURCE_MECHANISM:
        if needle.lower() in name.lower():
            return mech
    return session.get("access_mechanism") or ""


def scrub(text: str) -> str:
    for pattern, repl in PATH_RULES:
        text = pattern.sub(repl, text)
    return text


def check_secrets(text: str, where: str) -> None:
    for pattern in SECRET_PATTERNS:
        m = pattern.search(text)
        if m:
            raise SystemExit(f"Possible credential in {where}: {m.group(0)[:12]}... (not written)")


def previews(zf: zipfile.ZipFile | None, sid: str, names: list[str]) -> dict:
    """Image outputs of this session, saved as web-sized JPEGs, keyed by test folder."""
    if zf is None:
        return {}
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    found: dict[str, list[str]] = {}
    prefix = sid[:12]
    for member in names:
        parts = member.split("/")
        if len(parts) < 4 or parts[1] != prefix or not member.lower().endswith(IMAGE_EXT):
            continue
        test_dir, filename = parts[2], parts[-1]
        try:
            img = Image.open(io.BytesIO(zf.read(member)))
            img.load()
        except Exception:
            continue
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, "white")
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        img.thumbnail((1400, 1400))
        dest = OUT / "outputs" / sid / (Path(filename).stem + ".jpg")
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, quality=82, optimize=True)
        found.setdefault(test_dir, []).append(f"outputs/{sid}/{dest.name}")
    return found


def summary(session: dict, group: str, featured: set[str]) -> dict:
    runs = session.get("test_runs") or []
    final = runs[-1] if runs else {}
    total = ((session.get("usage") or {}).get("total") or {})
    with_handbook = group == "G3"
    return {
        "id": session["id"],
        "source": session.get("source_name", ""),
        "task": session.get("retrieval_task", "") or final.get("retrieval_task", ""),
        "mechanism": mechanism_of(session),
        "condition": "with_handbook" if with_handbook else "no_handbook",
        "outcome": final.get("outcome", ""),
        "runs": len(runs),
        "refinements": sum(1 for r in runs if r.get("handbook_changed")),
        "tokens": total.get("total_tokens"),
        "seconds": total.get("elapsed_seconds"),
        "featured": session["id"] in featured,
    }


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    sessions_dir, ids_file = Path(sys.argv[1]), Path(sys.argv[2])
    zf = zipfile.ZipFile(sys.argv[3]) if len(sys.argv) > 3 else None
    names = zf.namelist() if zf else []

    groups = {}
    for line in ids_file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            g, *ids = line.split()
            for sid in ids:
                groups[sid] = g

    sessions = {sid: json.loads((sessions_dir / f"{sid}.json").read_text(encoding="utf-8"))
                for sid in groups}
    featured = set()
    for source, place in FEATURED:
        for sid, s in sessions.items():
            if groups[sid] == "G3" and source.lower() in s.get("source_name", "").lower() \
                    and place.lower() in (s.get("retrieval_task") or "").lower():
                featured.add(sid)
                break
        else:
            print(f"warning: no with-handbook session for featured {source} / {place}")

    data_dir = OUT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for sid, s in sessions.items():
        s = dict(s)
        s.pop("control_key_names", None)
        s["_group"] = "with_handbook" if groups[sid] == "G3" else "no_handbook"
        s["_mechanism"] = mechanism_of(s)
        s["_previews"] = previews(zf, sid, names)
        text = scrub(json.dumps(s, ensure_ascii=False, separators=(",", ":")))
        check_secrets(text, sid)
        (data_dir / f"{sid}.json").write_text(text, encoding="utf-8")
        rows.append(summary(s, groups[sid], featured))

    order = list(MECHANISMS)
    rows.sort(key=lambda r: (r["condition"] != "with_handbook",
                             order.index(r["mechanism"]) if r["mechanism"] in order else 99,
                             r["source"], r["task"]))
    (data_dir / "index.json").write_text(
        json.dumps({"mechanisms": MECHANISMS, "sessions": rows}, ensure_ascii=False, indent=0),
        encoding="utf-8")
    n_prev = sum(1 for _ in (OUT / "outputs").rglob("*.jpg")) if (OUT / "outputs").exists() else 0
    print(f"{len(rows)} sessions, {len(featured)} featured, {n_prev} preview images")


if __name__ == "__main__":
    main()
