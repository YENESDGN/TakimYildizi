"""API tests with FastAPI's TestClient (docs/IDE_PROMPT.md §7, §9; Phase 5)."""

import base64
import struct

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.main import SETTINGS, _decode, app
from core.catalog import load_catalog
from core.synthetic import make_point_set, render_star_field

CONTRACT_KEYS = {"status", "abbr", "confidence", "score", "breakdown", "transform", "matches", "candidates",
                 "n_detected", "n_inliers", "timing_ms", "tangent_ra_deg", "tangent_dec_deg",
                 "stars", "lines_px", "annotated_image"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:   # runs the lifespan (catalog load)
        yield c


@pytest.fixture(scope="module")
def orion_png():
    rng = np.random.default_rng(11)
    stars, truth = make_point_set(load_catalog()["Ori"], rng, noise_px=0.0)
    img = render_star_field(stars, tuple(truth["image_size"]), rng, hot_pixels=0)
    ok, buf = cv2.imencode(".png", img)
    return buf.tobytes()


def _decode_data_url(url: str) -> np.ndarray:
    head, b64 = url.split(",", 1)
    assert head.startswith("data:image/")
    return cv2.imdecode(np.frombuffer(base64.b64decode(b64), np.uint8), cv2.IMREAD_COLOR)


def test_health_and_constellations(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["n_constellations"] == 10
    cons = client.get("/api/constellations").json()
    assert len(cons) == 10
    ori = next(c for c in cons if c["abbr"] == "Ori")
    assert ori["name_tr"] == "Avcı" and ori["name_en"] == "Orion" and ori["n_stars"] == 20


def test_recognize_end_to_end(client, orion_png):
    r = client.post("/api/recognize", files={"file": ("orion.png", orion_png, "image/png")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert CONTRACT_KEYS <= set(d)
    assert d["status"] == "ok" and d["abbr"] == "Ori" and d["name_tr"] == "Avcı"
    assert set(d["breakdown"]) >= {"weighted_inliers", "residual", "brightness_corr", "votes"}
    assert len(d["lines_px"]) == 23 and all(len(l) == 4 for l in d["lines_px"])
    assert d["stars"] and {"x", "y", "flux", "area", "peak", "saturated"} == set(d["stars"][0])
    assert d["image_size"] == [1600, 1067]
    assert _decode_data_url(d["annotated_image"]).shape == (1067, 1600, 3)
    assert "debug_images" not in d and "detection" in d["timing_ms"]


def test_recognize_debug_images(client, orion_png):
    d = client.post("/api/recognize", files={"file": ("o.png", orion_png, "image/png")},
                    data={"debug": "true", "k_mad": "5"}).json()
    assert list(d["debug_images"]) == ["gray", "background", "subtracted", "denoised", "mask",
                                       "components_overlay"]
    assert _decode_data_url(d["debug_images"]["mask"]).shape[:2] == (1067, 1600)
    assert d["params"]["detection"]["k_mad"] == 5.0


def test_bad_inputs(client):
    assert client.post("/api/recognize", files={"file": ("x.png", b"not an image", "image/png")}).status_code == 400
    assert client.post("/api/recognize", files={"file": ("x.gif", b"GIF89a", "image/gif")}).status_code == 415
    assert client.post("/api/recognize", files={"file": ("x.png", b"", "image/png")}).status_code == 400
    big = b"\x89PNG" + b"0" * int(SETTINGS.max_upload_mb * 1024 * 1024)
    assert client.post("/api/recognize", files={"file": ("x.png", big, "image/png")}).status_code == 413
    ok_png = cv2.imencode(".png", np.zeros((50, 50, 3), np.uint8))[1].tobytes()
    assert client.post("/api/recognize", files={"file": ("x.png", ok_png, "image/png")},
                       data={"k_mad": "99"}).status_code == 422
    assert client.post("/api/recognize").status_code == 422


def test_blank_image_is_unknown(client):
    png = cv2.imencode(".png", np.full((400, 600, 3), 10, np.uint8))[1].tobytes()
    d = client.post("/api/recognize", files={"file": ("blank.png", png, "image/png")}).json()
    assert d["status"] == "unknown" and d["abbr"] is None and d["lines_px"] == []


def _jpeg_with_orientation(img: np.ndarray, orientation: int) -> bytes:
    jpg = cv2.imencode(".jpg", img)[1].tobytes()
    tiff = (b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", 1)
            + struct.pack("<HHIHH", 0x0112, 3, 1, orientation, 0) + struct.pack("<I", 0))
    payload = b"Exif\x00\x00" + tiff
    app1 = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    return jpg[:2] + app1 + jpg[2:]


def test_exif_orientation_applied():
    img = np.zeros((200, 300, 3), np.uint8)       # h=200, w=300
    img[:20, :20] = 255                            # marker in the top-left corner
    out = _decode(_jpeg_with_orientation(img, 6))  # 6 = rotate 90 deg clockwise for display
    assert out.shape[:2] == (300, 200)
    assert out[:20, -20:].mean() > 200             # top-left marker moved to the top-right


def test_static_index_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
