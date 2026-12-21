"""Unit tests for the pure helpers in scripts/download_data.py (no network)."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("download_data", ROOT / "scripts" / "download_data.py")
dd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dd)


def test_sha256_file(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"takimyildizi")
    assert dd.sha256_file(p) == hashlib.sha256(b"takimyildizi").hexdigest()


def test_check_hyg_header(tmp_path):
    ok = tmp_path / "ok.csv"
    ok.write_text('"id","hip","proper","ra","dec","mag","rarad","decrad","con"\n1,2,,0,0,1,0,0,Ori\n')
    assert dd.check_hyg_header(ok) == []
    bad = tmp_path / "bad.csv"
    bad.write_text("id,hip,ra,dec,mag\n")
    assert set(dd.check_hyg_header(bad)) == {"proper", "rarad", "decrad", "con"}


MANIFEST = ROOT / "data" / "raw" / "MANIFEST.json"


@pytest.mark.skipif(not MANIFEST.exists(), reason="run scripts/download_data.py first")
def test_manifest_entries_match_files_on_disk():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert {"hyg", "constellation_lines"} <= manifest["files"].keys()
    for entry in manifest["files"].values():
        for field in ("url", "downloaded_at", "sha256", "filename"):
            assert entry[field]
        path = MANIFEST.parent / entry["filename"]
        if path.exists():  # raw files are gitignored; may be absent on a fresh clone
            assert dd.sha256_file(path) == entry["sha256"]
