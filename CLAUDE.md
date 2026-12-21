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
- Fazlar sırayla (0–6). Her faz sonunda: `pytest` → `docs/HANDOFF.md` güncelle → `feat(faz-N): ...` commit. **Push yapma.**
- Çıkış kriteri tutmazsa: HANDOFF'a yaz; bağımlı faz varsa dur ve kullanıcıya sor. Sayı uydurma, testi gevşetme.
- Spesifikasyondan sapma (veri biçimi, public API, algoritma adımı) gerekiyorsa kendi başına değiştirme; gerekçesiyle kullanıcıya sor.
- Komutlar: `.venv/bin/python ...`, `.venv/bin/pytest`.
