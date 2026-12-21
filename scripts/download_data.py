"""Download raw data files into data/raw/ and record them in data/raw/MANIFEST.json.

Sources:
  * HYG star database v4.1 (hygdata_v41.csv). The GitHub copy is frozen at
    v4.1; newer releases live on codeberg.org/astronexus/hyg. For bright stars
    the difference is negligible, so v4.1 is used.
  * Stellarium constellation lines: skycultures/western/constellationship.fab
    at tag v0.22.2 (legacy "fab" format: `abbr n_segments hip1 hip2 hip3 hip4 ...`,
    consecutive pairs are segments). If unreachable, falls back to the modern
    skycultures/modern/index.json (Stellarium 25.1+; `lines` are HIP polylines).

Usage:
    python scripts/download_data.py [--out data/raw] [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "raw"
MANIFEST_NAME = "MANIFEST.json"
USER_AGENT = "constellation-recognizer-data-fetch/0.1"
TIMEOUT_S = 120

HYG_URL = "https://raw.githubusercontent.com/astronexus/HYG-Database/main/hyg/CURRENT/hygdata_v41.csv"
HYG_REQUIRED_COLUMNS = ("hip", "proper", "mag", "rarad", "decrad", "con")

STELLARIUM_TAG = "v0.22.2"
STELLARIUM_FAB_URL = (
    f"https://raw.githubusercontent.com/Stellarium/stellarium/{STELLARIUM_TAG}"
    "/skycultures/western/constellationship.fab"
)
STELLARIUM_JSON_URL = (
    "https://raw.githubusercontent.com/Stellarium/stellarium/master/skycultures/modern/index.json"
)


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def check_hyg_header(path: Path) -> list[str]:
    """Return the required HYG columns missing from the CSV header (empty list = OK)."""
    with open(path, encoding="utf-8") as f:
        header = [c.strip().strip('"') for c in f.readline().split(",")]
    return [c for c in HYG_REQUIRED_COLUMNS if c not in header]


def download(url: str, dest: Path) -> None:
    """Stream `url` to `dest` atomically (via a .part file)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp, open(tmp, "wb") as f:
            shutil.copyfileobj(resp, f, length=1 << 20)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)


def load_manifest(out: Path) -> dict:
    p = out / MANIFEST_NAME
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"version": 1, "files": {}}


def save_manifest(out: Path, manifest: dict) -> None:
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (out / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def fetch(key: str, url: str, dest: Path, manifest: dict, force: bool, **meta) -> None:
    """Download `url` to `dest` unless an identical copy (same URL + sha256) is recorded."""
    prev = manifest["files"].get(key)
    if (not force and dest.exists() and prev and prev.get("url") == url
            and prev.get("sha256") == sha256_file(dest)):
        print(f"[skip] {dest.name}: already present, sha256 matches manifest")
        return
    print(f"[get ] {url}")
    download(url, dest)
    entry = {
        "filename": dest.name,
        "url": url,
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": sha256_file(dest),
        "size_bytes": dest.stat().st_size,
        **meta,
    }
    manifest["files"][key] = entry
    print(f"[ok  ] {dest.name}: {entry['size_bytes']:,} B, sha256 {entry['sha256'][:16]}…")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output dir (default: data/raw)")
    ap.add_argument("--force", action="store_true", help="re-download even if manifest matches")
    args = ap.parse_args(argv)

    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(out)

    try:
        hyg_path = out / "hygdata_v41.csv"
        fetch("hyg", HYG_URL, hyg_path, manifest, args.force,
              source="HYG Database v4.1", license="CC BY-SA 4.0",
              columns_used=list(HYG_REQUIRED_COLUMNS))
        missing = check_hyg_header(hyg_path)
        if missing:
            print(f"[err ] HYG header lacks columns: {missing}", file=sys.stderr)
            return 1

        manifest["files"].pop("constellation_lines_fallback", None)
        try:
            fetch("constellation_lines", STELLARIUM_FAB_URL, out / "constellationship.fab",
                  manifest, args.force, source="Stellarium", tag=STELLARIUM_TAG,
                  format="fab", license="GPL-2.0-or-later")
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"[warn] .fab unreachable ({exc}); using modern index.json fallback. "
                  "Note this in docs/HANDOFF.md.", file=sys.stderr)
            fetch("constellation_lines", STELLARIUM_JSON_URL, out / "modern_index.json",
                  manifest, args.force, source="Stellarium", tag="master",
                  format="json-polylines", license="GPL-2.0-or-later",
                  note="FALLBACK: v0.22.2 .fab was unreachable")
    finally:
        save_manifest(out, manifest)

    print(f"Manifest written: {out / MANIFEST_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
