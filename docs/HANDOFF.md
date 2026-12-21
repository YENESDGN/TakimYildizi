# HANDOFF — Notebook tarafı için devir notu

Bu dosya notebook tarafının tek bilgi kaynağıdır. Her faz sonunda güncellenir. Notebook tarafının geri bildirimi: [`notebooks/FINDINGS.md`](../notebooks/FINDINGS.md).

_Son güncelleme: 2026-12-21 (Faz 1)_

## 1. Durum

| Faz | İş | Durum | Tarih |
|---|---|---|---|
| 0 | Repo iskeleti, `download_data.py` | **bitti** | 2026-12-21 |
| 1 | Katalog (`build_catalog.py`, `catalog.py`, `config.py`, `models.py`) | **bitti** | 2026-12-21 |
| 2 | Üçgen eşleştirme, puanlama, `make_point_set` (+ §13 yeniden merkezleme, `min_side_px`) | açık | |
| 3 | Yıldız tespiti, `render_star_field`, `make_synthetic.py` | açık | |
| 4 | Pipeline, çizim, `evaluate.py` | açık | |
| 5 | API | açık | |
| 6 | Web arayüzü | açık | |

**Notebook tarafı şu an ne yapabilir:** `load_catalog()` ile şablonları yükleyip çizebilir. `Constellation.project(ra0, dec0)` ve `gnomonic_unproject` ile yeniden merkezleme deneyleri yapabilir. Parametre nesnelerini oluşturup `to_dict()` / `from_dict()` ile JSON'a yazıp okuyabilir. Eşleştirici henüz yok (Faz 2).

## 2. Kurulum ve çalıştırma

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .                    # notebook'larda `import core` için
python scripts/download_data.py     # data/raw/ + MANIFEST.json
python scripts/build_catalog.py     # data/catalog.json (commit'li; ham veri değişmedikçe gerekmez)
pytest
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

### Henüz yok

`core.detection.detect_stars`, `core.matching.recognize`, `core.pipeline.run`, `core.render.render_result`, `core.synthetic.*`. Hedef imzalar için [IDE_PROMPT.md §4](IDE_PROMPT.md).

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
| `invariant_tol` | 0.015 | KD-tree sorgu yarıçapı (değişmez uzayı) | 0.005–0.03 |
| `max_hypotheses` | 300 | Takımyıldızı başına tutulan hipotez sayısı | 50–1000 |
| `r_min_px` | 3.0 | En küçük eşleşme yarıçapı (px) | 2–6 |
| `r_frac` | 0.04 | Son eşleşme yarıçapı / yansıtılmış şablon çapı | 0.02–0.08 |
| `r_frac_coarse` | 0.15 | Ön doğrulama yarıçapı oranı (§13.1) | 0.08–0.25 |
| `recenter_top_k` | 3 | Yeniden merkezlenecek hipotez sayısı (§13.1) | 1–5 |
| `recenter_iters` | 2 | Yeniden merkezleme adım sayısı. 0 verilirse kapalıdır. (§13.1) | 0–3 |
| `score` | `ScoreParams()` | Puanlama | aşağıda |

### `ScoreParams`
| Alan | Varsayılan | Anlam | Önerilen tarama |
|---|---|---|---|
| `w_inliers` | 0.4 | w1: parlaklık ağırlıklı eşleşme oranı | 0–1 (toplam 1) |
| `w_residual` | 0.2 | w2: 1 − ortalama artık / r | 0–1 |
| `w_brightness` | 0.2 | w3: max(0, Spearman ρ) | 0–1 |
| `w_votes` | 0.2 | w4: normalize üçgen oyu | 0–1 |
| `min_matches_for_corr` | 3 | Eşleşme sayısı bunun altındaysa ρ = 0 alınır | 3–5 |
| `margin_scale` | 0.2 | Güven formülündeki m | 0.1–0.4 |
| `min_inliers` | 4 | Altındaysa sonuç "tanınamadı" | 3–6 |
| `min_score` | 0.5 | S1 bunun altındaysa sonuç "tanınamadı" | 0.3–0.7 |
| `n_candidates` | 3 | Raporlanan aday sayısı | — |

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

### `results/*.csv`

Henüz yok (Faz 4).

## 6. Son değerlendirme özeti

Henüz değerlendirme yok.

## 7. Bilinen sorunlar ve açık sorular

- **Kraliçe (Cas) yalnızca 5 yıldızdan oluşuyor.** `min_inliers = 4` ile yanlış pozitife en yatkın şablon (FINDINGS). Faz 2'den sonra boş alan testinde ayrıca ölçülmeli.
- **`invariant_tol` varsayılanı:** FINDINGS 0.02 öneriyor; henüz onaylanmadı, spesifikasyondaki 0.015 değeri duruyor. Faz 2'de kullanıcıya sorulacak.
- **`min_side_px` birimi:** Değer "çalışma çözünürlüğü px" cinsinden tanımlandı. Ancak `recognize(stars, ...)` yıldızları orijinal px ile alıyor. Ölçek bilgisinin `recognize` fonksiyonuna nasıl ulaşacağı Faz 2'de netleşecek; imza değişirse değişiklik günlüğüne yazılacak.
- `adaptive_block_size` ve `adaptive_c` varsayılanları geçici; Faz 3'te tespit testleriyle gözden geçirilecek.

## 8. Değişiklik günlüğü

- 2026-12-21, Faz 0: repo iskeleti oluşturuldu.
- 2026-12-21, Faz 1, **FINDINGS öneri 1 ve 2 kullanıcı tarafından onaylandı** (IDE_PROMPT §13):
  - `catalog.json` yıldızlarına `ra_deg` ve `dec_deg` alanları eklendi.
  - `core.catalog.gnomonic_unproject` ve `Constellation.project` eklendi.
  - `MatchParams` sınıfına `r_frac_coarse`, `recenter_top_k`, `recenter_iters` ve `min_side_px` eklendi.
  - `MatchResult` sınıfına `tangent_ra_deg` ve `tangent_dec_deg` eklendi. `transform` artık bu teğet noktasına göredir.
- 2026-12-21, Faz 1: `ScoreParams` ağırlıkları spesifikasyondaki `(w1, w2, w3, w4)` tuple'ı yerine adlandırılmış alanlar oldu: `w_inliers`, `w_residual`, `w_brightness`, `w_votes`. Spesifikasyonun eşik sabitleri de parametre oldu: `min_matches_for_corr` (3), `n_candidates` (3).
