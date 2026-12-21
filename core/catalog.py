"""Constellation catalog: loading data/catalog.json and gnomonic projection helpers.

Template coordinate convention ("image convention", degrees):
    x = -xi, y = -eta
i.e. north up, east left, y axis pointing down — the same handedness as a
photograph. The axis flip happens ONLY in ``_tangent_to_template`` /
``_template_to_tangent``; nothing else in the code base flips axes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "catalog.json"


# ---------------------------------------------------------------------------
# Projection
# ---------------------------------------------------------------------------

def _tangent_to_template(xi: np.ndarray, eta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Tangent-plane standard coordinates (radians) -> template coordinates (degrees).
    The single place where the image-convention axis flip is defined."""
    return -np.degrees(xi), -np.degrees(eta)


def _template_to_tangent(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Exact inverse of ``_tangent_to_template``."""
    return -np.radians(x), -np.radians(y)


def gnomonic_project(ra_deg, dec_deg, ra0_deg: float, dec0_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """Project sky positions onto the tangent plane at (ra0, dec0).

    Returns template coordinates (x, y) in degrees, image convention
    (north up, east left, y down). Points with cos c <= 0 (>= 90 deg away)
    have no gnomonic image and come out as NaN.
    """
    ra = np.radians(np.asarray(ra_deg, dtype=float))
    dec = np.radians(np.asarray(dec_deg, dtype=float))
    ra0, dec0 = np.radians(ra0_deg), np.radians(dec0_deg)
    dra = ra - ra0
    cos_c = np.sin(dec0) * np.sin(dec) + np.cos(dec0) * np.cos(dec) * np.cos(dra)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = np.cos(dec) * np.sin(dra) / cos_c
        eta = (np.cos(dec0) * np.sin(dec) - np.sin(dec0) * np.cos(dec) * np.cos(dra)) / cos_c
    xi = np.where(cos_c > 0, xi, np.nan)
    eta = np.where(cos_c > 0, eta, np.nan)
    return _tangent_to_template(xi, eta)


def gnomonic_unproject(x, y, ra0_deg: float, dec0_deg: float) -> tuple[np.ndarray, np.ndarray]:
    """Inverse of ``gnomonic_project``: template (x, y) degrees -> (ra_deg, dec_deg).

    RA is returned in [0, 360).
    """
    xi, eta = _template_to_tangent(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    ra0, dec0 = np.radians(ra0_deg), np.radians(dec0_deg)
    rho = np.hypot(xi, eta)
    c = np.arctan(rho)
    sin_c, cos_c = np.sin(c), np.cos(c)
    with np.errstate(divide="ignore", invalid="ignore"):
        eta_over_rho = np.where(rho > 0, eta / rho, 0.0)
    dec = np.arcsin(np.clip(cos_c * np.sin(dec0) + eta_over_rho * sin_c * np.cos(dec0), -1.0, 1.0))
    ra = ra0 + np.arctan2(xi * sin_c, rho * np.cos(dec0) * cos_c - eta * np.sin(dec0) * sin_c)
    return np.degrees(ra) % 360.0, np.degrees(dec)


def unit_vector_center(ra_deg, dec_deg) -> tuple[float, float]:
    """Mean direction of sky positions (mean of unit vectors) -> (ra_deg in [0,360), dec_deg).

    Unlike an arithmetic RA mean this is correct across the 0h/24h wrap.
    """
    ra = np.radians(np.asarray(ra_deg, dtype=float))
    dec = np.radians(np.asarray(dec_deg, dtype=float))
    v = np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], axis=-1).mean(axis=0)
    ra0 = np.degrees(np.arctan2(v[1], v[0])) % 360.0
    dec0 = np.degrees(np.arctan2(v[2], np.hypot(v[0], v[1])))
    return float(ra0), float(dec0)


# ---------------------------------------------------------------------------
# Catalog types
# ---------------------------------------------------------------------------

@dataclass
class CatalogStar:
    hip: int
    name: str | None
    mag: float
    ra_deg: float
    dec_deg: float
    x: float
    """Template x, degrees, image convention, projected about the constellation centre."""
    y: float
    use_for_matching: bool


@dataclass
class Constellation:
    abbr: str
    name_tr: str
    name_en: str
    center_ra_deg: float
    center_dec_deg: float
    stars: list[CatalogStar]
    lines: list[tuple[int, int]]
    """Pairs of indices into ``stars``."""

    # Cached numpy views (built in __post_init__).
    xy: np.ndarray = field(init=False, repr=False)
    """(N, 2) template coordinates of all stars, degrees."""
    radec: np.ndarray = field(init=False, repr=False)
    """(N, 2) RA/Dec of all stars, degrees."""
    mags: np.ndarray = field(init=False, repr=False)
    match_idx: np.ndarray = field(init=False, repr=False)
    """Indices (into ``stars``) of the use_for_matching stars."""

    def __post_init__(self) -> None:
        self.xy = np.array([[s.x, s.y] for s in self.stars], dtype=float).reshape(-1, 2)
        self.radec = np.array([[s.ra_deg, s.dec_deg] for s in self.stars], dtype=float).reshape(-1, 2)
        self.mags = np.array([s.mag for s in self.stars], dtype=float)
        self.match_idx = np.flatnonzero([s.use_for_matching for s in self.stars])

    def project(self, ra0_deg: float, dec0_deg: float) -> np.ndarray:
        """Re-project all stars about another tangent point -> (N, 2) template coords, degrees.

        Used by recentering (§13.1); about the constellation centre this
        reproduces ``xy``.
        """
        x, y = gnomonic_project(self.radec[:, 0], self.radec[:, 1], ra0_deg, dec0_deg)
        return np.column_stack([x, y])


@dataclass
class Catalog:
    version: int
    built_at: str
    sources: dict[str, Any]
    params: dict[str, Any]
    constellations: list[Constellation]
    cache: dict[Any, Any] = field(default_factory=dict, repr=False, compare=False)
    """Derived data computed on first use (e.g. catalog triangles per MatchParams); not serialised."""

    @property
    def abbrs(self) -> list[str]:
        return [c.abbr for c in self.constellations]

    def __getitem__(self, abbr: str) -> Constellation:
        for c in self.constellations:
            if c.abbr == abbr:
                return c
        raise KeyError(abbr)

    def __contains__(self, abbr: str) -> bool:
        return any(c.abbr == abbr for c in self.constellations)

    def __iter__(self):
        return iter(self.constellations)

    def __len__(self) -> int:
        return len(self.constellations)

    def select(self, abbrs: tuple[str, ...] | list[str] | None) -> list[Constellation]:
        """Constellations whose abbr is in ``abbrs`` (catalog order); None = all.
        Unknown abbreviations raise ``KeyError``."""
        if abbrs is None:
            return list(self.constellations)
        missing = [a for a in abbrs if a not in self]
        if missing:
            raise KeyError(f"not in catalog: {missing}")
        wanted = set(abbrs)
        return [c for c in self.constellations if c.abbr in wanted]


def catalog_from_dict(data: dict[str, Any]) -> Catalog:
    constellations = [
        Constellation(
            abbr=c["abbr"],
            name_tr=c["name_tr"],
            name_en=c["name_en"],
            center_ra_deg=float(c["center_ra_deg"]),
            center_dec_deg=float(c["center_dec_deg"]),
            stars=[CatalogStar(**s) for s in c["stars"]],
            lines=[(int(a), int(b)) for a, b in c["lines"]],
        )
        for c in data["constellations"]
    ]
    return Catalog(
        version=int(data["version"]),
        built_at=data["built_at"],
        sources=data.get("sources", {}),
        params=data.get("params", {}),
        constellations=constellations,
    )


def load_catalog(path: str | Path = DEFAULT_CATALOG_PATH) -> Catalog:
    """Load data/catalog.json (written by scripts/build_catalog.py)."""
    with open(path, encoding="utf-8") as f:
        return catalog_from_dict(json.load(f))
