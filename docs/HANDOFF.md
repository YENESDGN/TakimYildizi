# HANDOFF — Notebook tarafı için devir notu

Bu dosya notebook tarafının tek bilgi kaynağıdır. Her faz sonunda güncellenir. Notebook tarafının geri bildirimi: [`notebooks/FINDINGS.md`](../notebooks/FINDINGS.md).

_Son güncelleme: 2026-12-22 (Faz 6, bütün fazlar tamamlandı)_

## 1. Durum

| Faz | İş | Durum | Tarih |
|---|---|---|---|
| 0 | Repo iskeleti, `download_data.py` | **bitti** | 2026-12-21 |
| 1 | Katalog (`build_catalog.py`, `catalog.py`, `config.py`, `models.py`) | **bitti** | 2026-12-21 |
| 2 | Üçgen eşleştirme, puanlama, `make_point_set` (+ §13 yeniden merkezleme, `min_side_px`) | **bitti**: FINDINGS varyant A (§13.6) ile top-1 0.945 (hedef ≥ 0.90), boş alanda "tanınamadı" 0.970 | 2026-12-22 |
| 3 | Yıldız tespiti, `render_star_field`, `make_synthetic.py` | **bitti**: parlak yıldız (m ≤ 3) recall 1.000, konum hatası 0.046 px | 2026-12-22 |
| 4 | Pipeline, çizim, `evaluate.py` | **bitti**: `results/eval_synthetic.csv` üretildi; uçtan uca top-1 0.76 (sıcak pikseller, bkz. §7) | 2026-12-22 |
| 5 | API | **bitti**: 7 API testi yeşil (EXIF yönelimi dahil) | 2026-12-22 |
| 6 | Web arayüzü | **bitti**: `uvicorn api.main:app` ile yerel demo; README'de adımlar var | 2026-12-22 |

**Notebook tarafı şu an ne yapabilir:**
- Katalog: `load_catalog()`, izdüşüm fonksiyonları, `Constellation.project` (Faz 1).
- **Nokta kümesi düzeyinde eşleştirme deneyleri (Faz 2):** `make_point_set` / `make_random_point_set` ile veri üretilir, `recognize(..., image_size=...)` ile tanınır. `MatchParams` / `ScoreParams` taraması, sağlamlık eğrileri, eksen kayması deneyleri ve boş alan yanlış pozitif oranı ölçülebilir. **Öncelik §7'deki puanlama sorunu.**
- **Tespit deneyleri (Faz 3):** `detect_stars(img, params, debug=True)` ara görüntüleri döndürür. `render_star_field` ve `scripts/make_synthetic.py` ile görüntü seti üretilebilir. `02_tespit_ayari.ipynb` başlayabilir; öncelik §7'deki sıcak piksel sorunu.

## 2. Kurulum ve çalıştırma

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .                    # notebook'larda `import core` için
python scripts/download_data.py     # data/raw/ + MANIFEST.json
python scripts/build_catalog.py     # data/catalog.json (commit'li; ham veri değişmedikçe gerekmez)
pytest
uvicorn api.main:app                # web demo: http://127.0.0.1:8000/
python scripts/evaluate.py --set synthetic --seed 0
```

Geliştirme ortamı: Python 3.14, opencv-python 5.1.0, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, fastapi 0.168.3.

## 3. Public API

### `core.catalog`

```python
load_catalog(path: str | Path = DEFAULT_CATALOG_PATH) -> Catalog
gnomonic_project(ra_deg, dec_deg, ra0_deg, dec0_deg) -> (x, y)      # derece, görüntü konvansiyonu
gnomonic_unproject(x, y, ra0_deg, dec0_deg) -> (ra_deg, dec_deg)    # tersi; RA [0, 360)
unit_vector_center(ra_deg, dec_deg) -> (ra0_deg, dec0_deg)          # birim vektör ortalaması
```

- **Görüntü konvansiyonu:** $x = -\xi$, $y = -\eta$ (derece). Kuzey yukarıda, doğu solda, y ekseni aşağı bakar. Eksen çevirme yalnızca `core/catalog.py` içindeki `_tangent_to_template` / `_template_to_tangent` çiftinde yapılır.
- Gnomonik izdüşümü olmayan noktalar (cos c ≤ 0) `NaN` döner.

Tipler:
- `Catalog(version, built_at, sources, params, constellations)`. Kullanım: `catalog["Ori"]`, `"Ori" in catalog`, `len()`, iterasyon, `catalog.abbrs`, `catalog.select(abbrs | None) -> list[Constellation]`.
- `Constellation(abbr, name_tr, name_en, center_ra_deg, center_dec_deg, stars: list[CatalogStar], lines: list[tuple[int, int]])`. Yüklemede hazırlanan numpy alanları:
  - `xy`: (N, 2) şablon koordinatı, derece
  - `radec`: (N, 2)
  - `mags`: (N,)
  - `match_idx`: `use_for_matching` olan yıldızların indeksleri

  `project(ra0_deg, dec0_deg) -> (N, 2)`: başka bir teğet noktasına göre yeniden izdüşüm (§13.1).
- `CatalogStar(hip, name, mag, ra_deg, dec_deg, x, y, use_for_matching)`.

### `core.models`

- `Star(x, y, flux, area, peak, saturated)`: x ve y orijinal px.
- `DetectionResult(stars, scale, debug=None)`: `scale` için çalışma çözünürlüğü = orijinal × scale.
- `MatchResult(status, abbr, confidence, score, breakdown, transform, matches, candidates, n_detected, n_inliers, timing_ms={}, tangent_ra_deg=None, tangent_dec_deg=None)` ve `.to_dict()`.
  - `transform`: (`tangent_ra_deg`, `tangent_dec_deg`) noktasına göre izdüşürülmüş şablondan görüntüye 2×3 benzerlik dönüşümü.
  - `matches[].template_idx`: `Constellation.stars` listesine indekstir.

### `core.matching`

```python
recognize(stars: list[Star], catalog: Catalog, params: MatchParams, *,
          image_size: tuple[int, int] | None = None, scale: float = 1.0) -> MatchResult
```
- `image_size`: (genişlik, yükseklik), orijinal px. Görüntü merkezi optik eksen kabul edilir ve yeniden merkezleme (§13.1) için gereklidir. **`None` verilirse yeniden merkezleme atlanır.**
- `scale`: `DetectionResult.scale`. `min_side_px` filtresi orijinal px üzerinde `min_side_px / scale` olarak uygulanır. Nokta kümeleri için 1.0.
- Akış:
  1. Görüntü üçgenleri, `min_side_px` filtresinden sonra katalog KD-tree'sinde sorgulanır.
  2. Yönelimi tutarlı her eşleşme bir hipotez ve takımyıldızına bir oy sayılır. Takımyıldızı başına en iyi `max_hypotheses` hipotez tutulur.
  3. Ön doğrulama vektörel yapılır: 3 köşeden en küçük kareler benzerliği kurulur, `r_frac_coarse` içinde kalan farklı yıldızlar sayılır.
  4. Takımyıldızı başına en iyi `recenter_top_k` hipotez yeniden merkezlenir; her adımda `cv2.estimateAffinePartial2D` (LMEDS) ile dönüşüm yeniden kestirilir.
  5. Dar yarıçap `r` ile son eşleşme yapılır, tüm eşleşmelerle bir kez `cv2.estimateAffinePartial2D` (RANSAC, eşik = `r`) çalıştırılır, eşleşmeler yeniden sayılır ve puanlanır.
- Katalog üçgenleri ilk çağrıda hesaplanır. `(enabled_constellations, min_angle_deg, ambiguity_tol)` anahtarıyla `catalog.cache` içinde saklanır.
- **`status == "unknown"` olduğunda:** `abbr`, `transform`, `tangent_*` alanları `None`, `matches` boş liste olur. `score`, `breakdown`, `n_inliers` ve `confidence` en iyi adayın değerleriyle doldurulur (neden reddedildiğini görmek için). `candidates` her zaman doludur.
- **`breakdown`:** Dört sözleşme anahtarı (`weighted_inliers`, `residual` = 1 − ē/r, `brightness_corr` = max(0, ρ), `votes` = v̂) formüldeki **ağırlıksız terimlerdir**, yani S = Σ wᵢ·terimᵢ. Ham değerler ek anahtarlarda: `residual_px`, `rho`, `votes_raw`, `radius_px`.
- Yardımcılar: `image_center`, `apply_transform`, `fit_similarity_lsq`, `fit_similarity_cv`, `greedy_match`, `catalog_index`, `generate_hypotheses`.

### `core.triangles`

```python
build_triangles(points, min_angle_deg, ambiguity_tol, min_side=0.0) -> TriangleSet
vertex_correspondences(tri_a, i, tri_b, j) -> list[(verts_a, verts_b)]
```
- `TriangleSet`: `verts` (T, 3) kanonik sırada, `inv` (T, 2), `orient` ±1, `amb12`, `amb23`, `sides`.
- Kanonik sıra: k. köşe, L_{k+1} kenarının karşısındaki köşedir. Belirsiz sıralamada uygun permütasyonlar hipotez olarak üretilir ve her biri ayrıca yönelim kontrolünden geçer.

### `core.scoring`

```python
score_candidate(template_mags, matched, residuals_px, radius_px, matched_flux, votes, max_votes, params) -> (S, breakdown)
confidence(s1, s2, params) -> float
is_unknown(n_inliers, s1, params) -> bool
spearman(a, b) -> float
```

### `core.synthetic`

```python
make_point_set(template, rng, rotation_deg=None, scale_px=None, noise_px=0.5, drop_frac=0.2,
               extra_frac=0.3, image_size=(1600, 1067), *, offset_deg=None,
               scale_frac_range=(0.3, 0.8), margin_px=20.0, extra_mag_range=(-1.0, 4.5),
               flux_zero_point=2e4, flux_noise=0.3, psf_sigma=1.5, saturation_level=250.0) -> (stars, truth)
make_random_point_set(rng, n_stars=None, image_size=(1600, 1067), *, n_range=(8, 25), ...) -> (stars, truth)
```
- **Fiziksel kamera modeli (kullanıcı onaylı):**
  - Yıldızlar, optik eksen T'ye göre gnomonik izdüşürülür; döndürülüp ölçeklenir ve T görüntü merkezine düşer.
  - Takımyıldızının karedeki yerini T ile takımyıldızı merkezi arasındaki açı (`offset_deg`) belirler. Bu yüzden eksen dışı bozulma gerçekçidir.
  - `offset_deg=None` verilirse kare içinde rastgele bir konum seçilir ve açı bu konumdan hesaplanır. Rastgele seçilen ölçek, şablon kareye sığacak şekilde sınırlanır.
- `scale_px`: şablon çapının px karşılığı (merkez izdüşümünde). Yalnızca `use_for_matching` yıldızları kullanılır.
- `truth` alanları:
  - Temel: `abbr`, `image_size`, `rotation_deg`, `scale_px`, `px_per_deg`, `offset_deg`, `tangent_ra_deg`, `tangent_dec_deg`.
  - `transform`: T'ye göre izdüşürülmüş şablondan görüntüye.
  - Üretim parametreleri ve sayılar: `noise_px`, `drop_frac`, `extra_frac`, `n_real`, `n_fake`, `n_dropped`, `n_outside`.
  - Her yıldız için: `star_template_idx` (sahte nokta ise −1), `true_xy` (gürültüsüz konum).

### `core.detection`

```python
detect_stars(image_bgr, params: DetectionParams, debug: bool = False) -> DetectionResult
to_gray_u8(image) -> np.ndarray      # BGR/BGRA/gri; 8 bit dışı girdi min-max ile 0..255'e gerilir
threshold_mask(denoised, params) -> np.ndarray (uint8 0/255)
debug_to_u8(img) -> np.ndarray       # görüntüleme için float debug görüntüsünü 8 bite gerer
DEBUG_KEYS = ("gray", "background", "subtracted", "denoised", "mask", "components_overlay")
```
- Koordinatlar orijinal px'tedir, piksel merkezi konvansiyonuyla: `x_orig = (x_work + 0.5) / scale − 0.5`.
- `Star.area` çalışma çözünürlüğü px cinsindendir. `Star.peak`, 8 bit gri görüntüdeki en yüksek değerdir.
- Akı: bileşen üzerinde `subtracted` değerlerinin toplamı. Merkez: `max(subtracted, 0)` ağırlıklı.
- Uzama: geometrik ikinci momentlerden eksen oranı √(λ1/λ2). Kovaryansa 1/12 eklenir, böylece 2 px'lik bileşenler sonsuz uzama almaz.
- Filtreden geçmek için akı > 0 olmalı.
- Debug görüntüleri çalışma çözünürlüğündedir:
  - `gray`, `background`: u8
  - `subtracted`, `denoised`: **float32** (görüntülemek için `debug_to_u8`)
  - `mask`: u8 0/255
  - `components_overlay`: BGR. Tutulan bileşenler yeşil ve sarı halkalı, filtrelenenler kırmızı.

### `core.synthetic.render_star_field`

```python
render_star_field(stars, image_size, rng, psf_sigma=(1.0, 2.0), bg_gradient=(0.0, 40.0),
                  noise_sigma=(2.0, 5.0), hot_pixels=30, saturation=True, *,
                  bg_level=(15.0, 45.0), hot_pixel_value=(150.0, 255.0), trails=0,
                  trail_brightness=(40.0, 120.0), psf_radius_sigmas=5.0) -> np.ndarray (BGR u8)
```
- Her yıldız, integrali `Star.flux` olan bir Gauss PSF olarak çizilir; koordinat konvansiyonu `make_point_set` ile aynıdır.
- Skaler değer olduğu gibi kullanılır. `(lo, hi)` verilirse görüntü başına bir kez rastgele seçilir.
- `saturation=False` verilirse en parlak tepe 250'nin altında kalacak şekilde akılar ölçeklenir.
- `make_point_set(..., drop_mode="random" | "faintest")` (§13.7). `truth` artık her yıldızın kadirini (`mags`) de içeriyor.

### `scripts/make_synthetic.py`

```bash
python scripts/make_synthetic.py --n-per-class 10 --seed 0 [--n-empty 20] [--drop-mode faintest]
    [--image-size 1600 1067] [--drop-frac 0.2] [--extra-frac 0.3] [--psf-sigma 1 2]
    [--bg-level 15 45] [--bg-gradient 0 40] [--noise-sigma 2 5] [--hot-pixels 30] [--trail-prob 0.2]
```
- Çıktı `data/synthetic/` altına yazılır: `<abbr>_<i>.png`, `empty_<i>.png` ve her görüntü için `<ad>.json`.
- JSON, `make_point_set` truth'una ek olarak o görüntünün `render` parametrelerini içerir.
- Ayrıca `labels.csv` (`filename,true_abbr,truth`; boş alan için `true_abbr=none`) ve `params.json` yazılır.
- Her görüntünün RNG'si `SeedSequence(seed).spawn` ile ayrılır, böylece set yeniden üretilebilir.
- Nokta gürültüsü 0 tutulur; konum hatasını tespit adımının kendisi üretir.

### `core.pipeline`

```python
run(image_bgr, catalog, params: PipelineParams, debug: bool = False) -> (DetectionResult, MatchResult)
```
- `recognize(..., image_size=(w, h), scale=det.scale)` çağırır (§13.3).
- `MatchResult.timing_ms` alanına `detection` ve `pipeline_total` eklenir.

### `core.render`

```python
render_result(image_bgr, match, catalog, params: RenderParams) -> np.ndarray   # kopya, BGR u8
project_template(match, catalog) -> (N, 2) | None   # şablonun tüm yıldızları, görüntü px
project_lines(match, catalog) -> [[x1, y1, x2, y2], ...]   # API'deki lines_px
ascii_fold(text) -> str
```
- Şablon, `(tangent_ra_deg, tangent_dec_deg)` noktasına göre yeniden izdüşürülür ve `transform` ile görüntüye taşınır (§13.1). Bu işleme sönük uç noktalar da dahildir.
- Eşleşen yıldızlara halka çizilir; halka, eşleşen şablon yıldızının yansıtıldığı konuma konur.
- Köşeye ad ve güven yüzdesi yazılır.
- **OpenCV yazı tipleri yalnızca ASCII destekler.** Bu yüzden görüntüdeki etiket ASCII'ye katlanır ("Avci %51"); Türkçe ad web arayüzünde HTML olarak gösterilir.
- Sonuç "unknown" ise görüntüye yalnızca "Taninamadi" etiketi yazılır. Hedef imzalar için [IDE_PROMPT.md §4](IDE_PROMPT.md).

### API (`api/main.py`)

`uvicorn api.main:app` komutuyla çalışır. Katalog açılışta bir kez yüklenir. `web/` klasörü `/` adresinden statik olarak servis edilir.

- **`GET /api/health`** → `{status, version, n_constellations, catalog_built_at}`
- **`GET /api/constellations`** → `[{abbr, name_tr, name_en, n_stars, n_match_stars, n_lines}]` (etkin takımyıldızları)
- **`POST /api/recognize`** (multipart)
  - Alanlar:
    - `file`: JPEG veya PNG, ≤ 15 MB
    - `debug`: bool, varsayılan false
    - `k_mad`: float, isteğe bağlı, 1–10 arası; gelişmiş panel için
  - Yanıt:
    - `MatchResult` alanlarının tamamı
    - `name_tr`, `name_en`, `image_size` [w, h]
    - `stars` (`Star` dict listesi, orijinal px)
    - `lines_px` [[x1, y1, x2, y2]] (orijinal px)
    - `annotated_image` (data URL, JPEG; uzun kenarı en fazla 2000 px)
    - `params` (kullanılan `PipelineParams`)
    - `debug=true` verilirse `debug_images`: `{gray, background, subtracted, denoised, mask, components_overlay}`, `mask` PNG, diğerleri JPEG data URL; float görüntüler `debug_to_u8` ile gerilmiş.
  - Hatalar:
    - 415: tür JPEG ya da PNG değil
    - 413: dosya 15 MB'tan büyük
    - 400: boş ya da çözülemeyen görsel
    - 422: `k_mad` aralık dışında ya da `file` eksik
- EXIF yönelimi `cv2.imdecode(IMREAD_COLOR)` ile uygulanır; test edildi. Koordinatlar yönelimi düzeltilmiş görüntüye göredir.
- Sabitler `ApiSettings` sınıfındadır: yükleme sınırı, kabul edilen türler, JPEG kalitesi, gösterim boyutu, `k_mad` aralığı.

## 4. Parametreler (`core/config.py`)

Bütün parametre sınıfları `frozen` dataclass:
- Değişiklik için `dataclasses.replace(p, k_mad=3.5)` kullanılır.
- Hash'lenebilirler, önbellek anahtarı olarak kullanılabilirler.
- `p.to_dict()` iç içe dict döner.
- `Cls.from_dict(d)`: eksik anahtarlar varsayılanı alır, bilinmeyen anahtar `ValueError` verir, JSON listeleri tuple'a çevrilir.
- `PipelineParams(detection, match, render)` sınıfında `match.score` bir `ScoreParams` nesnesidir.

### `CatalogParams`
| Alan | Varsayılan | Anlam | Önerilen tarama |
|---|---|---|---|
| `match_mag_limit` | 4.0 | Eşleştirmede kullanılan en sönük kadir. Daha sönük yıldızlar yalnızca çizimde kullanılır. | 3.5–5.0 (kataloğu yeniden üretmek gerekir) |

### `DetectionParams` (Faz 3'te kullanılacak)
| Alan | Varsayılan | Anlam | Önerilen tarama |
|---|---|---|---|
| `max_side` | 1600 | Çalışma çözünürlüğünde uzun kenar | 800–2400 |
| `bg_ksize` | 51 | Arka plan median çekirdeği (tek sayı) | 21–101 |
| `denoise_sigma` | 1.0 | Gauss sigma (çalışma px) | 0–2 |
| `threshold_method` | `"mad"` | `"mad"` / `"otsu"` / `"adaptive"` | üçü de |
| `k_mad` | 4.0 | Eşik: median + k·1.4826·MAD | 3–6 |
| `adaptive_block_size` | 51 | `adaptive` yöntemi için komşuluk (tek sayı) | 21–101 |
| `adaptive_c` | -5.0 | `adaptive` yönteminde yerel ortalamadan çıkarılan sabit | -15–0 |
| `min_area` | 2 | En küçük bileşen alanı (px) | 1–5 |
| `max_area_frac` | 0.002 | En büyük bileşen alanı / görüntü alanı | 0.0005–0.005 |
| `max_elongation` | 3.0 | Uzama sınırı (ikinci momentlerden) | 2–5 |
| `saturation_level` | 250 | Bu tepe değerinde veya üstünde `saturated=True` | 230–255 |
| `top_n` | 25 | Tutulan en parlak yıldız sayısı | 15–40 |

### `MatchParams` (Faz 2'de kullanılacak)
| Alan | Varsayılan | Anlam | Önerilen tarama |
|---|---|---|---|
| `enabled_constellations` | `None` (hepsi) | Etkin kısaltmalar (tuple) | — |
| `min_angle_deg` | 10.0 | En küçük iç açı sınırı (dejenere üçgen filtresi) | 5–20 |
| `ambiguity_tol` | 0.02 | Kenar sıralaması belirsizliği eşiği | 0–0.05 |
| `min_side_px` | 30.0 | Görüntü üçgeninde en kısa kenar (çalışma px). Katalog üçgenlerine uygulanmaz. §13.2 | 0–60 |
| `invariant_tol` | **0.02** | KD-tree sorgu yarıçapı (değişmez uzayı). Spesifikasyonda 0.015'ti; FINDINGS önerisi kullanıcı tarafından onaylandı. | 0.005–0.03 |
| `max_hypotheses` | 300 | Takımyıldızı başına tutulan hipotez sayısı | 50–1000 |
| `r_min_px` | 3.0 | En küçük eşleşme yarıçapı (px) | 2–6 |
| `r_frac` | 0.04 | Son eşleşme yarıçapı / yansıtılmış şablon çapı | 0.02–0.08 |
| `r_frac_coarse` | **0.08** | Ön doğrulama yarıçapı oranı (§13.1). 0.15'ten düşürüldü; yoğun alanlarda tesadüfi yıldızları ödüllendiriyordu (§13.6). | 0.05–0.15 |
| `recenter_top_k` | 3 | Yeniden merkezlenecek hipotez sayısı (§13.1) | 1–5 |
| `recenter_iters` | 2 | Yeniden merkezleme adım sayısı. 0 verilirse kapalıdır. (§13.1) | 0–3 |
| `score` | `ScoreParams()` | Puanlama | aşağıda |

### `ScoreParams`
| Alan | Varsayılan | Anlam | Önerilen tarama |
|---|---|---|---|
| `w_inliers` | 0.4 | w1: eşleşme oranı n/M (§13.6) | 0–1 (toplam 1) |
| `w_residual` | **0.5** | w2: 1 − ortalama artık / r | 0–1 |
| `w_brightness` | **0.1** | w3: max(0, Spearman ρ) | 0–1 |
| `w_votes` | **0.0** | w4: normalize üçgen oyu (büyük şablonları kayırdığı için kapalı) | 0–0.2 |
| `min_matches_for_corr` | 3 | Eşleşme sayısı bunun altındaysa ρ = 0 alınır | 3–5 |
| `margin_scale` | 0.2 | Güven formülündeki m | 0.1–0.4 |
| `min_inliers` | 4 | Altındaysa sonuç "tanınamadı" | 3–6 |
| `min_score` | **0.77** | S1 bunun altındaysa sonuç "tanınamadı" | 0.65–0.85 |
| `n_candidates` | 3 | Raporlanan aday sayısı | — |
| `rank_eligible_first` | False | **Spesifikasyonda yok, tarama için eklendi.** True verilirse `n_inliers ≥ min_inliers` olan adaylar S'den önce sıralanır. False, §5.4'ün harfiyen uygulanmasıdır. Etkisi için bkz. §7. | True / False |

### `RenderParams` (Faz 4)
Renkler BGR. Alanlar: `line_color`, `line_thickness`, `ring_color`, `ring_radius_px`, `ring_thickness`, `label_color`, `label_bg_color`, `font_scale`, `font_thickness`, `show_star_names`, `star_name_color`, `star_name_font_scale`, `scale_with_image` (kalınlıklar 1600 px referansına göre ölçeklenir). Tarama gerekmez.

## 5. Veri dosyaları

### `data/raw/` (git'e girmez; yalnızca `MANIFEST.json` girer)

| Dosya | Kaynak | Not |
|---|---|---|
| `hygdata_v41.csv` | HYG Database v4.1 (GitHub kopyası v4.1'de donduruldu) | Kullanılan sütunlar: `hip, proper, mag, rarad, decrad, con`. `ra` **saat** cinsindendir; yalnızca birim kontrolü için okunur. |
| `constellationship.fab` | Stellarium `v0.22.2`, `skycultures/western/` | Her satır: `abbr n_seg hip1 hip2 ...`. Yedek JSON kullanılmadı. |
| `MANIFEST.json` | `download_data.py` | Her dosya için `filename, url, downloaded_at, sha256, size_bytes` ve kaynak/lisans bilgisi |

### `data/catalog.json` (commit'li)

```
{
  "version": 1,
  "built_at": "ISO-8601 UTC",
  "sources": {"hyg": {filename, url, downloaded_at, sha256, source, license}, "constellation_lines": {..., tag, format}},
  "params": {"match_mag_limit": 4.0},
  "constellations": [
    {"abbr", "name_tr", "name_en", "center_ra_deg", "center_dec_deg",
     "stars": [{"hip", "name" (HYG proper | null), "mag", "ra_deg", "dec_deg", "x", "y", "use_for_matching"}],
     "lines": [[i, j], ...]}
  ]
}
```

- `stars` en parlaktan sönüğe sıralıdır. Bütün yıldızlar en az bir çizginin uç noktasıdır.
- `x` ve `y` merkeze göre gnomonik izdüşümdür (derece, görüntü konvansiyonu).
- `lines` tekrarsızdır: aynı segmentin a-b ve b-a hali birleştirildi.

| abbr | yıldız | m ≤ 4 | çizgi | merkez (RA, Dec) |
|---|---|---|---|---|
| Ori | 20 | 10 | 23 | (82.89, 6.73) |
| UMa | 18 | 17 | 19 | (162.61, 54.91) |
| Cas | 5 | 5 | 4 | (14.85, 60.36) |
| Cyg | 10 | 9 | 9 | (305.03, 39.76) |
| Leo | 9 | 9 | 10 | (158.12, 19.42) |
| Sco | 13 | 12 | 12 | (252.74, −34.25) |
| Gem | 17 | 12 | 16 | (105.03, 24.03) |
| Tau | 12 | 10 | 12 | (66.95, 18.61) |
| Per | 11 | 10 | 10 | (51.84, 42.46) |
| Boo | 9 | 8 | 9 | (217.62, 26.44) |

Bütün HIP numaraları HYG'de bulundu; eksik yıldız yok. m ≤ 4 sayıları FINDINGS.md ile aynı. Avcı için el yönelimi çapraz çarpımı 108,5 çıkıyor (notebook ile aynı).

### `data/samples/real/labels.csv`

Şablon: `filename,true_abbr,source,notes`. Takımyıldızı içermeyen görsel için `true_abbr=none`.

### `results/eval_<set>.csv` + `results/eval_<set>_params.json` (`scripts/evaluate.py`)

```bash
python scripts/evaluate.py --set synthetic|real|all --seed 0 [--n-per-class 10] [--params p.json] [--out results/] [--workers 8]
```
- `--set synthetic`: `data/synthetic/` kullanılır. Set yoksa ya da `seed` / `n_per_class` farklıysa `make_synthetic` ile yeniden üretilir.
- `--set real`: `data/samples/real/labels.csv` okunur; görsel yoksa atlanır.
- `--params`: `PipelineParams` JSON'u. Kısmi dict olabilir; notebook taramaları bu yolla yapılabilir.

CSV'de her görüntü bir satırdır. Sütunlar:
- **Sonuç:** `image, set, true_abbr, pred_abbr ("none" = tanınamadı), status, correct, in_top3, confidence, score, weighted_inliers, residual, brightness_corr, votes, n_detected, n_inliers, runtime_ms, candidates ("Ori:0.912;Tau:0.53;...")`
- **Üretim parametreleri (yalnız sentetik):** `rotation, scale, offset_deg, noise_px, drop_frac, extra_frac, drop_mode, psf_sigma, noise_sigma, hot_pixels, trails`
- **Tespit kalitesi (sentetik truth'a göre, 3 px eşleşme):**
  - `det_precision`: tespitlerden gerçek bir kaynağa denk gelenlerin oranı
  - `det_recall`: tüm kaynaklar (yıldızlar ve sahte noktalar)
  - `det_recall_bright`: m ≤ 3 olan kaynaklar
  - `det_pos_err_px`
- Boş alan görüntülerinde `correct` değeri, sonuç "tanınamadı" ise True olur.

`_params.json` içeriği: `set`, `created_at`, `git_commit`, `seed`, `n_per_class`, `catalog`, `pipeline_params` (tam dict), `summary` ve sentetik set için `generation_params`.

## 6. Son değerlendirme özeti

### Uçtan uca sentetik değerlendirme (Faz 4): `results/eval_synthetic.csv`

Koşullar: seed 0; sınıf başına 10 ve 20 boş alan (120 görüntü). Varsayılan `make_synthetic` ayarları: %20 eksik, %30 sahte, 30 sıcak piksel, %20 olasılıkla uçak izi.

| Ölçüm | Değer |
|---|---|
| Top-1 (100 takımyıldızı görüntüsü) | **0.760** |
| Top-3 | 0.860 |
| Emin ama yanlış sonuç | 2 / 100 |
| Sınıf başına | Ori 1.00, Sco 1.00, Gem 0.90, Cyg 0.80, Leo 0.80, Boo 0.70, Per 0.70, Tau 0.70, Cas 0.50, UMa 0.50 |
| Boş alanda "tanınamadı" | 0.950 (1 yanlış pozitif: Cas) |
| Tespit: parlak recall / konum hatası / precision | 0.993 / 0.066 px / **0.472** |
| Ortalama süre | ~640 ms / görüntü (8 işçi paralel çalışırken; tek görüntü ~260 ms) |

Nokta kümesi düzeyindeki 0.945'e göre düşüş tespitten geliyor: precision 0.47, yani tespitlerin yaklaşık yarısı sahte. Kaynak sıcak pikseller (§7).

### Güncel: varsayılanlar §13.6 (FINDINGS varyant A), 2026-12-22

Kaynak `tests/test_matching.py` (`pytest -s`). Koşullar: seed 0; rastgele dönme, ölçek ve konum (fiziksel model); %20 eksik, %30 sahte, 0.5 px gürültü.

| Ölçüm | Değer | Hedef |
|---|---|---|
| Top-1 (10 takımyıldızı × 20) | **0.945** | ≥ 0.90 ✔ |
| Top-3 (adaylar arasında) | 0.970 | — |
| Sınıf başına top-1 | Ori, Sco, Gem, Tau, Per, Boo 1.00; Cas 0.95; Cyg, Leo 0.85; UMa 0.80 | — |
| İdeal koşulda top-1 | 1.000 | — |
| Boş alanda "tanınamadı" (100 deneme) | **0.970** | "çoğunlukla" ✔ |
| Doğru takımyıldızında doğru eşleşen / gerçek yıldız | 0.960 | — |
| 25° eksen kaymasında artık hata: yeniden merkezleme yok → 2 adım | 4.09 px → 0.09 px | — |

Notebook tarafının bağımsız test seti (seed 20): top-1 0.932, boş alanda "tanınamadı" 0.953 (FINDINGS).

### Önceki: spesifikasyon varsayılanları (2026-12-21)

Henüz `results/*.csv` yok (Faz 4). Faz 2'de nokta kümesi düzeyinde ölçülen değerler aşağıda. Kaynak `tests/test_matching.py`, `pytest -s` ile çıktısı görülür. Koşullar: seed 0, varsayılan parametreler, rastgele dönme/ölçek/konum (fiziksel model), %20 eksik, %30 sahte, 0.5 px gürültü.

| Ölçüm | Değer | Hedef |
|---|---|---|
| Top-1 (10 takımyıldızı × 20) | **0.810** | ≥ 0.90 (**tutmadı**) |
| Top-3 (doğru takımyıldızı adaylar arasında) | 0.915 | — |
| Sınıf başına top-1 | Ori 1.00, Gem 1.00, Per 0.95, Sco 0.90, Leo 0.85, UMa 0.80, Tau 0.75, Cyg 0.70, Cas 0.60, Boo 0.55 | — |
| İdeal koşul top-1 (gürültü, eksik ve sahte yok) | 1.000 | — |
| Boş alanda "tanınamadı" oranı (100 deneme) | 0.590 | "çoğunlukla" (> 0.5) |
| Doğru takımyıldızında doğru eşleşen / gerçek yıldız | 0.940 | — |
| 25° eksen kaymasında ortalama artık hata: yeniden merkezleme yok → 2 adım | 5.21 px → **0.10 px** | — |
| Ortalama süre / tanıma | ~30 ms (p95 ~45 ms) | — |

`min_inliers` / `min_score` / `rank_eligible_first` taraması (10 × 20 deneme ve 200 boş alan, seed 0):

| rank_eligible_first | min_inliers | min_score | top-1 | boş alan "tanınamadı" |
|---|---|---|---|---|
| False | 4 | 0.50 | 0.81 | 0.65 |
| False | 4 | 0.60 | 0.81 | 0.79 |
| False | 4 | 0.65 | 0.78 | 0.93 |
| False | 5 | 0.50 | 0.75 | 0.86 |
| True | 4 | 0.50 | 0.88 | 0.14 |
| True | 4 | 0.60 | 0.85 | 0.73 |
| True | 4 | 0.65 | 0.81 | 0.92 |
| True | 5 | 0.60 | 0.77 | 0.89 |

İki hedefi (top-1 ≥ %90 ve boş alanda çoğunlukla "tanınamadı") birlikte sağlayan bir eşik bulunamadı. Darboğaz eşik değerleri değil, puan formülünün ayırt etme gücü (§7).

## 7. Bilinen sorunlar ve açık sorular

- **Kraliçe (Cas) yalnızca 5 yıldızdan oluşuyor.** `min_inliers = 4` ile yanlış pozitife en yatkın şablon (FINDINGS). Faz 2'den sonra boş alan testinde ayrıca ölçülmeli.
- **[Çözüldü 2026-12-22 — §13.6]** Aşağıdaki puanlama sorunu FINDINGS varyant A ile giderildi. Kalan bedel: Büyükayı 0.80 (hataları "tanınamadı" türünde). Boş alan yanlış pozitiflerinin tamamı Kraliçe'den geliyor; `drop_mode="faintest"` (§13.7) ile yeniden ölçülecek.
- **[Tarihçe] Puan formülü gerçek eşleşmeyi rastlantısal eşleşmeden yeterince ayıramıyordu (top-1 %81).**
  - Eşleştirici doğru yıldızları buluyor: ideal koşulda %100, doğru eşleşme oranı %94. Hata puanlamada.
  - **Neden:** Yanlış bir hipotez kendi 3 köşesine tam oturur. 3 köşe ve tesadüfen yakalanan 1–2 yıldızla şu değerler çıkar: residual ≈ 1, ρ ≈ 1 (3–4 noktada sıra korelasyonu kolayca 1 olur), weighted_inliers yüksek (yakalanan yıldızlar parlaksa). Sonuç S ≈ 0.6–0.7 olur; doğru takımyıldızının S değeri de aynı aralıkta.
  - Ortalama bileşenler:

    | | weighted_inliers | residual | brightness_corr | n_inliers |
    |---|---|---|---|---|
    | Doğru takımyıldızı | 0.79 | 0.96 | 0.83 | 7.9 |
    | En iyi yanlış aday | 0.52 | 0.70 | 0.58 | 4.3 |
    | Boş alanda en iyi aday | 0.54 | 0.70 | 0.59 | 4.5 |

    **En ayırt edici özellik inlier sayısı, ama formülde doğrudan yer almıyor.**
  - Rastlantı hesabı: 25 rastgele yıldız ve r = 0.04·çap ≈ 20 px ile her şablon yıldızı için tesadüfi eşleşme olasılığı yaklaşık %2. Binlerce hipotez arasında 4–5 inlier'lı rastlantılar sık görülür.
- **Boo (%55) ve Cas (%60) en zayıf sınıflar.**
  - Boo'da Arcturus (m = −0.05) toplam parlaklık ağırlığının yaklaşık %70'ini taşıyor. Arcturus'u içeren rastgele bir üçgen weighted_inliers ≈ 0.75 alıyor; bu yüzden Boo başka sınıflarda da en sık yanlış aday.
  - Cas yalnızca 5 yıldızlı (FINDINGS'teki uyarı doğrulandı).
- **Oy terimi UMa'yı kayırıyor.** v̂ = oy / en yüksek oy normalizasyonunda, katalog üçgeni çok olan UMa (680 üçgen; Cas'ta 10) rastgele görüntülerde de en çok oyu alıyor. Boş alan yanlış pozitiflerinin en sık sınıfı UMa.
- **Notebook tarafı için önerilen inceleme** (spesifikasyon değişikliği gerektirebilir, kullanıcı onayı lazım):
  1. Ağırlık ve eşik taraması (`w_*`, `min_inliers`, `min_score`, `rank_eligible_first`).
  2. Oyu takımyıldızının katalog üçgeni sayısına göre normalize etmek.
  3. Hipotezin kendi 3 köşesini dışarıda bırakıp kalan şablon yıldızlarından sayılan "bağımsız doğrulama" terimi.
  4. Yıldız yoğunluğundan beklenen rastlantısal inlier sayısına göre bir anlamlılık terimi (ör. −log P).
- **[Faz 3] Sıcak pikseller yanlış yıldız üretiyor.**
  - Gauss gürültü giderme tek piksellik sıcak pikseli yaklaşık 12 px'e yayıyor, bu yüzden `min_area = 2` onu elemiyor.
  - `render_star_field(hot_pixels=30)` ile görüntü başına yaklaşık 10 sahte tespit çıkıyor.
  - Hızlı deneme (40 görüntü): uçtan uca top-1 sıcak pikselli görüntülerde 30/40, sıcak pikselsiz görüntülerde 37/40. Nokta kümesi düzeyinde 0.945.
  - Spesifikasyonda olmayan bir adım gerektiği için çözüm uygulanmadı. Seçenekler: gürültü gidermeden önce 3×3 median, alanı gürültü giderilmemiş maskeden ölçmek, keskinlik (tepe / akı) filtresi.
  - **Notebook 02'de ölçülmeli, onay gerekir.**
- `fastapi.testclient` / Starlette, `httpx` için kullanımdan kaldırma (deprecation) uyarısı veriyor ve `httpx2` öneriyor. Spesifikasyon `httpx` dediği için değiştirilmedi; testler çalışıyor.
- Eşik yöntemleri: `otsu` sentetik görüntülerde çok az yıldız buluyor (UMa örneğinde 8; `mad` ve `adaptive` 25). Arka planı çıkarılmış görüntünün histogramı tek tepeli olduğu için Otsu'nun bu işe uygun olmaması bekleniyor.
- `adaptive_block_size` ve `adaptive_c` varsayılanları ayarlanmadı; notebook 02'de taranmalı.
- **[Faz 3] Sıcak pikseller yanlış yıldız üretiyor.**
  - Gauss gürültü giderme tek piksellik sıcak pikseli yaklaşık 12 px'e yayıyor, bu yüzden `min_area = 2` onu elemiyor.
  - `render_star_field(hot_pixels=30)` ile görüntü başına yaklaşık 10 sahte tespit çıkıyor.
  - Hızlı deneme (40 görüntü): uçtan uca top-1 sıcak pikselli görüntülerde 30/40, sıcak pikselsiz görüntülerde 37/40. Nokta kümesi düzeyinde 0.945.
  - Spesifikasyonda olmayan bir adım gerektiği için çözüm uygulanmadı. Seçenekler: gürültü gidermeden önce 3×3 median, alanı gürültü giderilmemiş maskeden ölçmek, keskinlik (tepe / akı) filtresi.
  - **Notebook 02'de ölçülmeli, onay gerekir.**
- `fastapi.testclient` / Starlette, `httpx` için kullanımdan kaldırma (deprecation) uyarısı veriyor ve `httpx2` öneriyor. Spesifikasyon `httpx` dediği için değiştirilmedi; testler çalışıyor.
- Eşik yöntemleri: `otsu` sentetik görüntülerde çok az yıldız buluyor (UMa örneğinde 8; `mad` ve `adaptive` 25). Arka planı çıkarılmış görüntünün histogramı tek tepeli olduğu için Otsu'nun bu işe uygun olmaması bekleniyor.
- `adaptive_block_size` ve `adaptive_c` varsayılanları ayarlanmadı; notebook 02'de taranmalı.

## 8. Değişiklik günlüğü

- 2026-12-21, Faz 0: repo iskeleti oluşturuldu.
- 2026-12-21, Faz 1, **FINDINGS öneri 1 ve 2 kullanıcı tarafından onaylandı** (IDE_PROMPT §13):
  - `catalog.json` yıldızlarına `ra_deg` ve `dec_deg` alanları eklendi.
  - `core.catalog.gnomonic_unproject` ve `Constellation.project` eklendi.
  - `MatchParams` sınıfına `r_frac_coarse`, `recenter_top_k`, `recenter_iters` ve `min_side_px` eklendi.
  - `MatchResult` sınıfına `tangent_ra_deg` ve `tangent_dec_deg` eklendi. `transform` artık bu teğet noktasına göredir.
- 2026-12-22, Faz 6:
  - `web/` eklendi (`index.html`, `app.js`, `style.css`; çatısız, Türkçe). Sonuç ve Ara adımlar sekmeleri ile `k_mad` kaydırıcısı var.
  - API, debug görüntülerini artık JPEG olarak döndürüyor; yalnızca `mask` PNG.
- 2026-12-22, Faz 5: `api/main.py` eklendi; `api` paketi `pyproject` içinde kuruluma dahil edildi.
- 2026-12-22, Faz 4:
  - `core.pipeline.run` ve `core.render` eklendi (`render_result`, `project_template`, `project_lines`, `ascii_fold`).
  - `scripts/evaluate.py` eklendi.
  - `results/eval_<set>.csv` ve `results/eval_<set>_params.json` şeması tanımlandı.
- 2026-12-22, Faz 3:
  - `core.detection` eklendi.
  - `core.synthetic.render_star_field` eklendi.
  - `make_point_set` için `drop_mode` argümanı eklendi (§13.7); `truth` artık `drop_mode` ve `mags` alanlarını da içeriyor.
  - `scripts/make_synthetic.py` eklendi.
- 2026-12-22, Faz 2 düzeltmesi (**kullanıcı onaylı, IDE_PROMPT §13.6**):
  - Puanın 1. terimi n/M oldu. `breakdown["weighted_inliers"]` artık n/M değerini taşıyor; parlaklık ağırlıklı eski değer `breakdown["brightness_weighted_inliers"]` anahtarında.
  - Yeni varsayılanlar: ağırlıklar 0.4/0.5/0.1/0.0, `min_score` 0.77, `r_frac_coarse` 0.08.
- 2026-12-21, Faz 2:
  - **`recognize` imzası genişletildi** (kullanıcı onaylı; mevcut çağrıları bozmaz): yalnızca anahtar kelimeyle verilen `image_size=None` ve `scale=1.0` argümanları eklendi.
  - **`make_point_set` fiziksel kamera modeline geçti** (kullanıcı onaylı). Yalnızca anahtar kelimeyle verilen yeni argümanlar: `offset_deg`, `scale_frac_range`, `margin_px`, `extra_mag_range`, `flux_zero_point`, `flux_noise`, `psf_sigma`, `saturation_level`.
  - `make_random_point_set` eklendi (boş alan verisi).
  - `MatchParams.invariant_tol` varsayılanı 0.015'ten **0.02**'ye çekildi (kullanıcı onaylı).
  - `ScoreParams.rank_eligible_first` eklendi. Varsayılanı False, yani spesifikasyondaki davranış korunuyor.
  - `MatchResult.breakdown` dört anahtarın yanına ham değer anahtarları aldı.
  - "unknown" durumunda alan doldurma kuralı belirlendi (§3).
  - `Catalog.cache` alanı eklendi (serileştirilmez).
  - Uygulama notu: 3 noktalı hipotez dönüşümleri, binlerce hipotezi tek seferde işlemek için kapalı form en küçük kareler benzerliğiyle kestiriliyor. Matematiksel olarak `estimateAffinePartial2D` ile aynı modeldir, yansıma içermez. Yeniden merkezleme adımları ve son yeniden kestirme `cv2.estimateAffinePartial2D` ile yapılıyor.
- 2026-12-21, Faz 1: `ScoreParams` ağırlıkları spesifikasyondaki `(w1, w2, w3, w4)` tuple'ı yerine adlandırılmış alanlar oldu: `w_inliers`, `w_residual`, `w_brightness`, `w_votes`. Spesifikasyonun eşik sabitleri de parametre oldu: `min_matches_for_corr` (3), `n_candidates` (3).
- 2026-12-22, web arayüzü yeniden tasarlandı (Impeccable ile; API ve özellikler değişmedi):
  - Lacivert kabuk, açık çalışma zemini (projektörde okunurluk için), kırmızı yalnızca yıldızlar ve eşleşen takımyıldızı için. Yazı tipleri `web/fonts/` içinde yerel (Alegreya, Alegreya Sans); CDN yok.
  - Sonuç görüntüsünde üç görünüm var: Sonuç / Karşılaştır (sürüklenebilir ayırıcı) / Orijinal.
  - Puan dökümü artık terim × ağırlık = katkı tablosu; toplam puan eşikle karşılaştırılıyor. Eşiğe çok yakın puanlar 3 haneyle gösteriliyor (ör. 0,766 < 0,77).
  - Ara adımlar numaralı şekiller olarak gösteriliyor. Büyütme penceresinde önceki/sonraki geçişi var ve pikseller yumuşatılmadan gösteriliyor.
  - Tasarım kararları `DESIGN.md`'de, ürün bilgisi `PRODUCT.md`'de.
