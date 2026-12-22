"""FastAPI app: recognition endpoint + static web UI (docs/IDE_PROMPT.md §7).

Run:  uvicorn api.main:app --reload     ->  http://127.0.0.1:8000/
"""

from __future__ import annotations

import base64
import dataclasses
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from core import __version__
from core.catalog import DEFAULT_CATALOG_PATH, load_catalog
from core.config import PipelineParams
from core.detection import DEBUG_KEYS, debug_to_u8
from core.pipeline import run
from core.render import project_lines, render_result

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"


@dataclass(frozen=True)
class ApiSettings:
    max_upload_mb: float = 15.0
    allowed_types: tuple[str, ...] = ("image/jpeg", "image/png")
    allowed_suffixes: tuple[str, ...] = (".jpg", ".jpeg", ".png")
    jpeg_quality: int = 90
    max_display_side: int = 2000
    """Annotated / debug images are downscaled to this long side for the response (coordinates stay original)."""
    k_mad_range: tuple[float, float] = (1.0, 10.0)


SETTINGS = ApiSettings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.catalog = load_catalog(DEFAULT_CATALOG_PATH)   # loaded once at start-up
    app.state.params = PipelineParams()
    yield


app = FastAPI(title="Takımyıldızı Tanıma API", version=__version__, lifespan=lifespan)


def _data_url(img: np.ndarray, fmt: str = ".jpg") -> str:
    h, w = img.shape[:2]
    if max(h, w) > SETTINGS.max_display_side:
        f = SETTINGS.max_display_side / max(h, w)
        img = cv2.resize(img, (round(w * f), round(h * f)), interpolation=cv2.INTER_AREA)
    args = [cv2.IMWRITE_JPEG_QUALITY, SETTINGS.jpeg_quality] if fmt == ".jpg" else []
    ok, buf = cv2.imencode(fmt, img, args)
    if not ok:
        raise HTTPException(500, "Görüntü kodlanamadı.")
    mime = "image/jpeg" if fmt == ".jpg" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def _decode(data: bytes) -> np.ndarray:
    """Decode JPEG/PNG; cv2.IMREAD_COLOR applies the EXIF orientation (display only — matching is rotation-invariant)."""
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None or img.size == 0:
        raise HTTPException(400, "Görsel çözülemedi: dosya bozuk ya da desteklenmeyen bir biçimde.")
    return img


@app.get("/api/health")
def health() -> dict[str, Any]:
    cat = app.state.catalog
    return {"status": "ok", "version": __version__, "n_constellations": len(cat), "catalog_built_at": cat.built_at}


@app.get("/api/constellations")
def constellations() -> list[dict[str, Any]]:
    cat, params = app.state.catalog, app.state.params
    return [{"abbr": c.abbr, "name_tr": c.name_tr, "name_en": c.name_en,
             "n_stars": len(c.stars), "n_match_stars": int(len(c.match_idx)), "n_lines": len(c.lines)}
            for c in cat.select(params.match.enabled_constellations)]


@app.post("/api/recognize")
def recognize_image(
    file: Annotated[UploadFile, File(description="JPEG veya PNG gece gökyüzü fotoğrafı (≤ 15 MB)")],
    debug: Annotated[bool, Form()] = False,
    k_mad: Annotated[float | None, Form()] = None,
) -> dict[str, Any]:
    suffix = Path(file.filename or "").suffix.lower()
    if file.content_type not in SETTINGS.allowed_types and suffix not in SETTINGS.allowed_suffixes:
        raise HTTPException(415, "Yalnızca JPEG ve PNG görseller kabul edilir.")
    limit = int(SETTINGS.max_upload_mb * 1024 * 1024)
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Dosya {SETTINGS.max_upload_mb:g} MB sınırını aşıyor.")
    if not data:
        raise HTTPException(400, "Boş dosya.")
    img = _decode(data)

    params: PipelineParams = app.state.params
    if k_mad is not None:
        lo, hi = SETTINGS.k_mad_range
        if not lo <= k_mad <= hi:
            raise HTTPException(422, f"k_mad {lo:g} ile {hi:g} arasında olmalı.")
        params = dataclasses.replace(params, detection=dataclasses.replace(params.detection, k_mad=k_mad))

    catalog = app.state.catalog
    det, match = run(img, catalog, params, debug=debug)
    out = match.to_dict()
    h, w = img.shape[:2]
    con = catalog[match.abbr] if match.abbr else None
    out.update(
        name_tr=con.name_tr if con else None,
        name_en=con.name_en if con else None,
        image_size=[w, h],
        stars=[dataclasses.asdict(s) for s in det.stars],
        lines_px=project_lines(match, catalog),
        annotated_image=_data_url(render_result(img, match, catalog, params.render)),
        params=params.to_dict(),
    )
    if debug and det.debug:
        # JPEG keeps noisy intermediate images small; the binary mask stays lossless PNG
        out["debug_images"] = {k: _data_url(debug_to_u8(det.debug[k]), ".png" if k == "mask" else ".jpg")
                               for k in DEBUG_KEYS}
    return out


if WEB_DIR.exists():  # after the API routes, so /api/* is never shadowed
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
