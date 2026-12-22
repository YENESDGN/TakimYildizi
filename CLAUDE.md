# CLAUDE.md — Takımyıldızı Tanıma Sistemi

Tam spesifikasyon: [docs/IDE_PROMPT.md](docs/IDE_PROMPT.md) (onaylanmış değişiklikler §13'te). Bu dosya kalıcı kuralların özetidir; çelişki olursa IDE_PROMPT geçerlidir.

**Her fazdan önce [notebooks/FINDINGS.md](notebooks/FINDINGS.md) oku** (notebook tarafının geri bildirimi; `notebooks` dalından gelir). "Onay gerekir" maddeleri kullanıcı onayı olmadan uygulanmaz.

## İş bölümü
- IDE tarafı: `core/`, `scripts/`, `tests/`, `api/`, `web/`.
- **`notebooks/` klasörüne dokunma** — notebook tarafı (`notebooks` dalı) yönetiyor; IDE tarafı sadece okur.
- Teslim sözleşmesi (güncel ve tutarlı tutulacak): public API, `data/catalog.json`, `results/*.csv` (+ `*_params.json`), `docs/HANDOFF.md`.

## İlkeler
- Klasik görüntü işleme; derin öğrenme / model eğitimi yok.
- Sadelik: veritabanı, auth, kuyruk, Docker, mikroservis, gereksiz soyutlama yok.
- Eşleştirme elle yazılır; astroalign / astrometry.net vb. bağımlılık yok.
- Sihirli sabit yok: ayarlanabilir her değer `core/config.py` dataclass'larında varsayılanıyla; fonksiyonlar parametre nesnesini argüman alır; parametre nesneleri `dict`'e çevrilebilir.
- Deterministik: rastgelelik içeren her fonksiyon `seed` veya `np.random.Generator` alır.
- Dışarı verilen tüm piksel koordinatları **orijinal görüntü çözünürlüğünde**.
- Dil: tanımlayıcı + docstring İngilizce; README, HANDOFF, arayüz metinleri Türkçe.
- Ortam: Python ≥ 3.11, `.venv` + `requirements.txt`, `pip install -e .`.

## Public API sözleşmesi (notebook tarafı buna bağlı)
`core/models.py`:
- `Star(x, y, flux, area, peak, saturated)` — x, y orijinal px; flux arka planı çıkarılmış toplam.
- `DetectionResult(stars: list[Star] (akıya göre azalan), scale: float, debug: dict[str, np.ndarray] | None)`
- `MatchResult(status "ok"|"unknown", abbr, confidence, score, breakdown{weighted_inliers, residual, brightness_corr, votes}, transform 2×3 şablon→görüntü | None, matches[{template_idx, star_idx, residual_px}], candidates[{abbr, score}] ilk 3, n_detected, n_inliers, timing_ms, tangent_ra_deg, tangent_dec_deg)` — transform, (tangent_ra_deg, tangent_dec_deg) merkezli izdüşüme göredir (§13.1).

Fonksiyonlar (imza değişirse HANDOFF değişiklik günlüğüne yaz):
- `core.catalog.load_catalog(path) -> Catalog`
- `core.detection.detect_stars(image_bgr, params: DetectionParams, debug=False) -> DetectionResult`
  - debug görüntüleri: `gray, background, subtracted, denoised, mask, components_overlay`
- `core.matching.recognize(stars, catalog, params: MatchParams, *, image_size=None, scale=1.0) -> MatchResult` (§13.3)
- `core.pipeline.run(image_bgr, catalog, params: PipelineParams, debug=False) -> (DetectionResult, MatchResult)`
- `core.render.render_result(image_bgr, match, catalog, params: RenderParams) -> np.ndarray`
- `core.synthetic.make_point_set(...)`, `core.synthetic.render_star_field(...)`

## Bilinen tuzaklar
- **Ayna:** eksen çevirme (x = −ξ, y = −η) yalnızca tek izdüşüm fonksiyonunda. El yönelimi testi (Betelgeuse–Bellatrix–Rigel çapraz çarpım > 0) bunu yakalar.
- **Birim:** HYG `ra` saat cinsinden → `rarad` / `decrad` kullan.
- **RA sarması:** merkez = birim vektör ortalaması, RA aritmetik ortalaması değil.
- **Doğrusal üçlüler:** kenar oranı yetmez, en küçük iç açı filtresi şart.
- **Ölçek:** iç küçültme sonrası koordinatları orijinal çözünürlüğe geri ölçekle.
- **Doyum:** satüre yıldızlarda akı sıralaması bozulur; eşitlikte alan.
- **Katalog dışı cisimler** (gezegen/uçak/uydu): eşleştirici aykırı noktalara dayanıklı olmalı.
- **`medianBlur`:** büyük çekirdek yalnızca 8-bit görüntüde.

## Çalışma şekli
- Fazlar sırayla (0–6). Her faz sonunda: `pytest` → `docs/HANDOFF.md` güncelle → `feat(faz-N): ...` commit. **Faz bitince dur ve kullanıcıya raporla**; bir sonraki faza kullanıcı "geç" deyince başla.
- **Push yalnızca kullanıcı isteyince.** `origin` HTTPS kimlik doğrulaması çalışmıyor; SSH ile: `git push git@github.com:YENESDGN/TakimYildizi.git main`.
- Notebook tarafının commit'leri `notebooks` dalındadır. Çekmek için: `git fetch git@github.com:YENESDGN/TakimYildizi.git notebooks` → yalnızca `notebooks/` değişmiş mi kontrol et → `git merge --ff-only FETCH_HEAD`.
- Çıkış kriteri tutmazsa: HANDOFF'a yaz; bağımlı faz varsa dur ve kullanıcıya sor. Sayı uydurma, testi gevşetme.
- Spesifikasyondan sapma (veri biçimi, public API, algoritma adımı) gerekiyorsa kendi başına değiştirme; gerekçesiyle kullanıcıya sor.
- Komutlar: `.venv/bin/python ...`, `.venv/bin/pytest`.

## Durum ve alınan kararlar (ayrıntı: docs/HANDOFF.md)

| Faz | Durum | Commit |
|---|---|---|
| 0 Repo, `download_data.py` | bitti | `96ec0b2` |
| 1 Katalog, izdüşüm, config, models | bitti | `4317ef4` |
| 2 Üçgenler, eşleştirme, puanlama, `make_point_set` | bitti: §13.6 ile top-1 0.945, boş alanda tanınamadı 0.970 | `3309740` + düzeltme |
| 3 Tespit, `render_star_field`, `make_synthetic.py` | bitti: parlak recall 1.0, konum hatası 0.05 px. Açık: sıcak pikseller (HANDOFF §7) | Faz 3 commit |
| 4 Pipeline, render, evaluate | bitti: uçtan uca top-1 0.76, boş alanda tanınamadı 0.95 | Faz 4 commit |
| 5 API | bitti: 7 test, EXIF dahil | Faz 5 commit |
| 6 Web | bitti: yerel demo `uvicorn api.main:app` | Faz 6 commit |

Kullanıcının onayladığı spesifikasyon değişiklikleri (IDE_PROMPT §13):
- **§13.1 Yeniden merkezleme:** katalog yıldızlarına `ra_deg`/`dec_deg`; `gnomonic_unproject`; `r_frac_coarse`, `recenter_top_k`, `recenter_iters`; `MatchResult.tangent_ra_deg/dec_deg`. `render.py` çizgileri teğet noktasına göre yeniden izdüşümle çizmeli (Faz 4).
- **§13.2 `min_side_px`:** yalnızca görüntü üçgenlerine uygulanır, çalışma px cinsinden.
- **§13.3 `recognize(..., *, image_size=None, scale=1.0)`:** `pipeline.run` bu ikisini `DetectionResult`'tan geçirmeli (Faz 4).
- **§13.4 Fiziksel kamera modeli:** `make_point_set` optik eksen = görüntü merkezi varsayımıyla üretir. `render_star_field` (Faz 3) de bununla tutarlı olmalı.
- **§13.5 `invariant_tol` = 0.02.**
- **§13.6 Puan formülü A:** 1. terim n/M (anahtar `weighted_inliers` korunur, eski değer `brightness_weighted_inliers`). Ağırlıklar 0.4/0.5/0.1/0.0, `min_score` 0.77, `r_frac_coarse` 0.08.
- **§13.7 `drop_mode="random"|"faintest"`** sentetik üreteçlerde (Faz 3).

Kendi verdiğim, HANDOFF'a yazılan uygulama kararları:
- `ScoreParams` ağırlıkları adlandırılmış alanlar: `w_inliers`, `w_residual`, `w_brightness`, `w_votes`. Ek parametreler: `min_matches_for_corr`, `n_candidates`.
- `ScoreParams.rank_eligible_first` (varsayılan **False**, spesifikasyon davranışı): yalnızca tarama için var.
- 3 noktalı hipotezler kapalı form en küçük kareler benzerliğiyle (vektörel) kestirilir; yeniden merkezleme ve son yeniden kestirme `cv2.estimateAffinePartial2D` ile (LMEDS / RANSAC) yapılır.
- `breakdown` dört terimi ağırlıksız tutar (S = Σ w·terim) ve ham değer anahtarları ekler. "unknown" durumunda `abbr`, `transform`, `tangent_*` alanları `None`, `matches` boş; puan alanları en iyi adayın değerlerini taşır.
- Katalog üçgenleri `Catalog.cache` içinde parametre anahtarıyla saklanır.

Puanlama sorunu §13.6 ile kapandı. Kalan bilinen sınırlar:
- Büyükayı top-1 0.80.
- Boş alan yanlış pozitiflerinin tamamı Kraliçe'den geliyor.
