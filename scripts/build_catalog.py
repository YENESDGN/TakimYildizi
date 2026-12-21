"""Build data/catalog.json from the raw HYG + Stellarium files (docs/IDE_PROMPT.md §3.3).

Usage:
    python scripts/build_catalog.py [--raw data/raw] [--out data/catalog.json] [--mag-limit 4.0]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from core.catalog import gnomonic_project, unit_vector_center
from core.config import CatalogParams

ROOT = Path(__file__).resolve().parents[1]

# (abbr, Turkish name, English name) — docs/IDE_PROMPT.md §3.2
CONSTELLATIONS: list[tuple[str, str, str]] = [
    ("Ori", "Avcı", "Orion"),
    ("UMa", "Büyükayı", "Ursa Major"),
    ("Cas", "Kraliçe", "Cassiopeia"),
    ("Cyg", "Kuğu", "Cygnus"),
    ("Leo", "Aslan", "Leo"),
    ("Sco", "Akrep", "Scorpius"),
    ("Gem", "İkizler", "Gemini"),
    ("Tau", "Boğa", "Taurus"),
    ("Per", "Perseus", "Perseus"),
    ("Boo", "Çoban", "Boötes"),
]

HYG_COLUMNS = ["hip", "proper", "mag", "ra", "rarad", "decrad", "con"]
COORD_DECIMALS = 6


# ---------------------------------------------------------------------------
# Line-file parsers -> {abbr: [(hip_a, hip_b), ...]}
# ---------------------------------------------------------------------------

def parse_fab(text: str) -> dict[str, list[tuple[int, int]]]:
    """Legacy Stellarium constellationship.fab: `abbr n_seg hip1 hip2 hip3 hip4 ...`."""
    out: dict[str, list[tuple[int, int]]] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        tokens = raw.split("#", 1)[0].split()
        if not tokens:
            continue
        abbr, n_seg, hips = tokens[0], int(tokens[1]), [int(t) for t in tokens[2:]]
        if len(hips) != 2 * n_seg:
            raise ValueError(f"line {lineno} ({abbr}): expected {2 * n_seg} HIPs, got {len(hips)}")
        out.setdefault(abbr, []).extend(zip(hips[0::2], hips[1::2]))
    return out


def parse_modern_json(text: str) -> dict[str, list[tuple[int, int]]]:
    """Stellarium 25.1+ skycultures/modern/index.json: `lines` are HIP polylines."""
    data = json.loads(text)
    out: dict[str, list[tuple[int, int]]] = {}
    for con in data["constellations"]:
        abbr = con["id"].split()[-1]
        segs = out.setdefault(abbr, [])
        for poly in con.get("lines", []):
            hips = [int(h) for h in poly if isinstance(h, (int, float)) or str(h).isdigit()]
            segs.extend(zip(hips[:-1], hips[1:]))
    return out


def load_lines(raw_dir: Path, manifest: dict) -> tuple[dict[str, list[tuple[int, int]]], str]:
    entry = manifest["files"]["constellation_lines"]
    text = (raw_dir / entry["filename"]).read_text(encoding="utf-8")
    fmt = entry.get("format", "fab")
    if fmt == "fab":
        return parse_fab(text), fmt
    return parse_modern_json(text), fmt


# ---------------------------------------------------------------------------
# Catalog building
# ---------------------------------------------------------------------------

def load_hyg(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, usecols=HYG_COLUMNS, low_memory=False)
    df = df[df["hip"].notna()].copy()
    df["hip"] = df["hip"].astype(int)
    # Unit sanity check: HYG `ra` is in HOURS, `rarad` in radians.
    if not np.allclose(np.degrees(df["rarad"]), df["ra"] * 15.0, atol=1e-3):
        raise ValueError("HYG rarad does not match ra (hours) * 15 deg — unexpected units")
    dup = df["hip"].duplicated(keep=False)
    if dup.any():
        print(f"[warn] {df.loc[dup, 'hip'].nunique()} duplicated HIP ids in HYG; keeping brightest",
              file=sys.stderr)
        df = df.sort_values("mag").drop_duplicates("hip", keep="first")
    return df.set_index("hip")


def build_constellation(abbr: str, name_tr: str, name_en: str,
                        segments: list[tuple[int, int]], hyg: pd.DataFrame,
                        params: CatalogParams) -> tuple[dict, list[int]]:
    """Return (constellation dict, missing HIP ids)."""
    hips_in_order = list(dict.fromkeys(h for seg in segments for h in seg))
    missing = [h for h in hips_in_order if h not in hyg.index]
    present = [h for h in hips_in_order if h in hyg.index]
    rows = hyg.loc[present]

    ra_deg = np.degrees(rows["rarad"].to_numpy())
    dec_deg = np.degrees(rows["decrad"].to_numpy())
    ra0, dec0 = unit_vector_center(ra_deg, dec_deg)
    x, y = gnomonic_project(ra_deg, dec_deg, ra0, dec0)

    stars = []
    for i, hip in enumerate(present):
        r = rows.loc[hip]
        mag = float(r["mag"])
        stars.append({
            "hip": int(hip),
            "name": None if pd.isna(r["proper"]) else str(r["proper"]),
            "mag": round(mag, 3),
            "ra_deg": round(float(ra_deg[i]), COORD_DECIMALS),
            "dec_deg": round(float(dec_deg[i]), COORD_DECIMALS),
            "x": round(float(x[i]), COORD_DECIMALS),
            "y": round(float(y[i]), COORD_DECIMALS),
            "use_for_matching": bool(mag <= params.match_mag_limit),
        })
    # Brightest first (stable for ties), then remap line endpoints to indices.
    order = sorted(range(len(stars)), key=lambda i: stars[i]["mag"])
    stars = [stars[i] for i in order]
    index_of = {s["hip"]: i for i, s in enumerate(stars)}

    lines: list[list[int]] = []
    seen: set[tuple[int, int]] = set()
    for a, b in segments:
        if a not in index_of or b not in index_of or a == b:
            continue
        ia, ib = index_of[a], index_of[b]
        key = (min(ia, ib), max(ia, ib))
        if key not in seen:
            seen.add(key)
            lines.append([ia, ib])

    return {
        "abbr": abbr,
        "name_tr": name_tr,
        "name_en": name_en,
        "center_ra_deg": round(ra0, COORD_DECIMALS),
        "center_dec_deg": round(dec0, COORD_DECIMALS),
        "stars": stars,
        "lines": lines,
    }, missing


def build_catalog(raw_dir: Path, params: CatalogParams) -> tuple[dict, dict[str, list[int]]]:
    manifest = json.loads((raw_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    line_map, fmt = load_lines(raw_dir, manifest)
    hyg = load_hyg(raw_dir / manifest["files"]["hyg"]["filename"])

    constellations, missing_all = [], {}
    for abbr, name_tr, name_en in CONSTELLATIONS:
        if abbr not in line_map:
            raise KeyError(f"{abbr} not found in constellation line file ({fmt})")
        con, missing = build_constellation(abbr, name_tr, name_en, line_map[abbr], hyg, params)
        constellations.append(con)
        if missing:
            missing_all[abbr] = missing

    sources = {
        key: {k: e[k] for k in ("filename", "url", "downloaded_at", "sha256") if k in e}
              | {k: e[k] for k in ("source", "tag", "format", "license") if k in e}
        for key, e in manifest["files"].items()
    }
    catalog = {
        "version": 1,
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": sources,
        "params": params.to_dict(),
        "constellations": constellations,
    }
    return catalog, missing_all


def main(argv: list[str] | None = None) -> int:
    defaults = CatalogParams()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=ROOT / "data" / "raw")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "catalog.json")
    ap.add_argument("--mag-limit", type=float, default=defaults.match_mag_limit)
    args = ap.parse_args(argv)

    params = CatalogParams(match_mag_limit=args.mag_limit)
    catalog, missing = build_catalog(args.raw, params)
    for abbr, hips in missing.items():
        print(f"[warn] {abbr}: HIP not found in HYG: {hips}", file=sys.stderr)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(catalog, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{'abbr':<5}{'stars':>6}{'match':>6}{'lines':>6}  center (ra, dec)")
    for c in catalog["constellations"]:
        n_match = sum(s["use_for_matching"] for s in c["stars"])
        print(f"{c['abbr']:<5}{len(c['stars']):>6}{n_match:>6}{len(c['lines']):>6}  "
              f"({c['center_ra_deg']:.2f}, {c['center_dec_deg']:.2f})")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
