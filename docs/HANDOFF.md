# HANDOFF — Notebook tarafı için devir notu

Bu dosya notebook tarafının tek bilgi kaynağıdır. Her faz sonunda güncellenir.

_Son güncelleme: 2026-12-21 (Faz 0)_

## 1. Durum

| Faz | İş | Durum | Tarih |
|---|---|---|---|
| 0 | Repo iskeleti, `download_data.py` | **bitti** | 2026-12-21 |
| 1 | Katalog (`build_catalog.py`, `catalog.py`, `config.py`, `models.py`) | açık | |
| 2 | Üçgen eşleştirme, puanlama, `make_point_set` | açık | |
| 3 | Yıldız tespiti, `render_star_field`, `make_synthetic.py` | açık | |
| 4 | Pipeline, çizim, `evaluate.py` | açık | |
| 5 | API | açık | |
| 6 | Web arayüzü | açık | |

## 2. Kurulum ve çalıştırma

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .                    # notebook'larda `import core` için
python scripts/download_data.py     # data/raw/ + MANIFEST.json
pytest
```

Geliştirme ortamı: Python 3.14, opencv-python 5.1.0, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2, fastapi 0.168.3.

## 3. Public API

Henüz uygulanmadı (Faz 1'den itibaren). Hedef sözleşme için [IDE_PROMPT.md §4](IDE_PROMPT.md).

## 4. Parametreler

Henüz yok (`core/config.py` Faz 1'de gelecek).

## 5. Veri dosyaları

### `data/raw/` (git'e girmez; `MANIFEST.json` girer)

| Dosya | Kaynak | Not |
|---|---|---|
| `hygdata_v41.csv` | HYG Database v4.1 (GitHub kopyası v4.1'de donduruldu) | Kullanılan sütunlar: `hip, proper, mag, rarad, decrad, con`. `ra` **saat** cinsindendir, kullanılmaz. |
| `constellationship.fab` | Stellarium `v0.22.2`, `skycultures/western/` | Satır: `abbr n_seg hip1 hip2 hip3 hip4 ...` (ardışık çiftler = segment). Yedek JSON kullanılmadı. |
| `MANIFEST.json` | `download_data.py` çıktısı | Her dosya için `filename, url, downloaded_at, sha256, size_bytes` + kaynak/lisans meta verisi. |

10 takımyıldızının hepsi `.fab` içinde mevcut (segment sayıları: Ori 23, UMa 19, Cas 4, Cyg 9, Leo 10, Sco 12, Gem 16, Tau 12, Per 10, Boo 9).

### `data/samples/real/labels.csv`

Şablon: `filename,true_abbr,source,notes`. Takımyıldızı içermeyen görsel için `true_abbr=none`. Görselleri kullanıcı ekleyecek.

### `data/catalog.json`, `results/*.csv`

Henüz üretilmedi (Faz 1 ve Faz 4).

## 6. Son değerlendirme özeti

Henüz değerlendirme yok.

## 7. Bilinen sorunlar ve açık sorular

- Yok.

## 8. Değişiklik günlüğü

- 2026-12-21 — Faz 0: repo iskeleti oluşturuldu.
