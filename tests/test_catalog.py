"""Catalog and projection tests (docs/IDE_PROMPT.md §9, Phase 1)."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from core.catalog import (
    DEFAULT_CATALOG_PATH,
    gnomonic_project,
    gnomonic_unproject,
    load_catalog,
    unit_vector_center,
)

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_ABBRS = ["Ori", "UMa", "Cas", "Cyg", "Leo", "Sco", "Gem", "Tau", "Per", "Boo"]

BETELGEUSE, BELLATRIX, RIGEL = 27989, 25336, 24436


@pytest.fixture(scope="module")
def catalog():
    return load_catalog(DEFAULT_CATALOG_PATH)


def _star(con, hip):
    return next(s for s in con.stars if s.hip == hip)


# --- the most important test: handedness -------------------------------------

def test_orion_handedness(catalog):
    """Betelgeuse upper-left, Bellatrix upper-right, Rigel lower-right; y points down.
    (Bel - Bet) x (Rig - Bet) > 0. If this fails the projection is mirrored."""
    ori = catalog["Ori"]
    bet, bel, rig = (np.array([_star(ori, h).x, _star(ori, h).y]) for h in (BETELGEUSE, BELLATRIX, RIGEL))

    assert bet[0] < bel[0], "Betelgeuse must be left of Bellatrix"
    assert rig[0] > bet[0], "Rigel must be right of Betelgeuse"
    assert bet[1] < rig[1] and bel[1] < rig[1], "Betelgeuse/Bellatrix must be above Rigel (y down)"

    a, b = bel - bet, rig - bet
    cross = a[0] * b[1] - a[1] * b[0]
    assert cross > 0
    # Value cross-checked independently in notebooks/00_veri_kesfi.ipynb (108.5 deg^2).
    assert cross == pytest.approx(108.5, abs=0.5)


# --- projection ----------------------------------------------------------------

def test_center_projects_to_origin():
    x, y = gnomonic_project([83.0], [-5.0], 83.0, -5.0)
    assert x[0] == pytest.approx(0.0, abs=1e-12) and y[0] == pytest.approx(0.0, abs=1e-12)


def test_north_up_east_left():
    ra0, dec0 = 120.0, 30.0
    x_n, y_n = gnomonic_project([ra0], [dec0 + 1.0], ra0, dec0)
    x_e, y_e = gnomonic_project([ra0 + 1.0], [dec0], ra0, dec0)
    assert y_n[0] < 0 and abs(x_n[0]) < 1e-9, "north must be up (negative y)"
    assert x_e[0] < 0, "east (increasing RA) must be left (negative x)"


def test_small_offsets_are_in_degrees():
    # 1 deg north of a tangent point on the equator is tan(1 deg) rad ~= 1.0001 deg away.
    _, y = gnomonic_project([0.0], [1.0], 0.0, 0.0)
    assert -y[0] == pytest.approx(np.degrees(np.tan(np.radians(1.0))), rel=1e-9)


def test_unproject_round_trip():
    rng = np.random.default_rng(0)
    for ra0, dec0 in [(0.0, 0.0), (359.5, 10.0), (83.0, -5.0), (200.0, 70.0), (15.0, -60.0)]:
        ra = (ra0 + rng.uniform(-15, 15, 50)) % 360
        dec = np.clip(dec0 + rng.uniform(-15, 15, 50), -89, 89)
        x, y = gnomonic_project(ra, dec, ra0, dec0)
        ra2, dec2 = gnomonic_unproject(x, y, ra0, dec0)
        dra = (ra2 - ra + 180) % 360 - 180
        assert np.allclose(dra * np.cos(np.radians(dec)), 0, atol=1e-9)
        assert np.allclose(dec2, dec, atol=1e-9)


def test_unproject_origin_is_tangent_point():
    ra, dec = gnomonic_unproject([0.0], [0.0], 250.0, -34.0)
    assert ra[0] == pytest.approx(250.0) and dec[0] == pytest.approx(-34.0)


def test_far_side_is_nan():
    x, _ = gnomonic_project([180.0], [0.0], 0.0, 0.0)
    assert np.isnan(x[0])


def test_unit_vector_center_handles_ra_wrap():
    ra0, dec0 = unit_vector_center([359.0, 1.0], [10.0, 10.0])
    assert min(ra0, 360 - ra0) == pytest.approx(0.0, abs=1e-9)  # not 180 (arithmetic mean)
    assert dec0 == pytest.approx(10.0, abs=0.01)


# --- catalog content -------------------------------------------------------------

def test_catalog_has_all_constellations(catalog):
    assert catalog.abbrs == EXPECTED_ABBRS
    assert catalog["Ori"].name_tr == "Avcı" and catalog["Boo"].name_en == "Boötes"


def test_hyg_units_via_known_star(catalog):
    """Betelgeuse: RA 5h55m10s = 88.79 deg, Dec +7.407 deg (rarad/decrad, not ra in hours)."""
    bet = _star(catalog["Ori"], BETELGEUSE)
    assert bet.name == "Betelgeuse"
    assert bet.ra_deg == pytest.approx(88.79, abs=0.02)
    assert bet.dec_deg == pytest.approx(7.407, abs=0.02)


def test_template_centered_on_unit_vector_mean(catalog):
    for con in catalog:
        ra0, dec0 = unit_vector_center(con.radec[:, 0], con.radec[:, 1])
        assert ra0 == pytest.approx(con.center_ra_deg, abs=1e-5)
        assert dec0 == pytest.approx(con.center_dec_deg, abs=1e-5)
        # Stored x, y equal a fresh projection about the stored centre.
        assert np.allclose(con.project(con.center_ra_deg, con.center_dec_deg), con.xy, atol=1e-5)


def test_lines_and_match_flags(catalog):
    limit = catalog.params["match_mag_limit"]
    for con in catalog:
        n = len(con.stars)
        assert con.lines, con.abbr
        assert all(0 <= a < n and 0 <= b < n and a != b for a, b in con.lines)
        # every star is a line endpoint (faint ones kept for drawing)
        assert {i for seg in con.lines for i in seg} == set(range(n))
        for s in con.stars:
            assert s.use_for_matching == (s.mag <= limit)
        assert list(con.mags) == sorted(con.mags), "stars are stored brightest first"


def test_match_star_counts(catalog):
    """m <= 4.0 counts, cross-checked in notebooks/FINDINGS.md."""
    expected = {"Ori": 10, "UMa": 17, "Cas": 5, "Cyg": 9, "Leo": 9,
                "Sco": 12, "Gem": 12, "Tau": 10, "Per": 10, "Boo": 8}
    assert {c.abbr: len(c.match_idx) for c in catalog} == expected


def test_select(catalog):
    assert [c.abbr for c in catalog.select(None)] == EXPECTED_ABBRS
    assert [c.abbr for c in catalog.select(("Leo", "Ori"))] == ["Ori", "Leo"]
    with pytest.raises(KeyError):
        catalog.select(("Xyz",))


# --- line-file parsers -----------------------------------------------------------

_spec = importlib.util.spec_from_file_location("build_catalog", ROOT / "scripts" / "build_catalog.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)


def test_parse_fab():
    text = "Ori 2  1 2 2 3\n\nCas 1 10 11\n"
    assert bc.parse_fab(text) == {"Ori": [(1, 2), (2, 3)], "Cas": [(10, 11)]}
    with pytest.raises(ValueError):
        bc.parse_fab("Ori 2 1 2 3\n")


def test_parse_modern_json_polylines():
    text = '{"constellations": [{"id": "CON modern Ori", "lines": [[1, 2, 3], [4, 5]]}]}'
    assert bc.parse_modern_json(text) == {"Ori": [(1, 2), (2, 3), (4, 5)]}
