# notebooks/

**Bu klasör ayrı yönetiliyor.** IDE tarafı (core kütüphanesi, betikler, API, web) bu klasöre dosya eklemez ve buradaki dosyaları değiştirmez.

Notebook tarafı yalnızca şunlara bağlıdır:

- `core` paketinin public API'si (`pip install -e .` sonrası `import core`)
- `data/catalog.json`
- `results/` altındaki CSV ve `*_params.json` dosyaları
- `docs/HANDOFF.md` (tek bilgi kaynağı: API imzaları, parametreler, tarama aralıkları, bilinen sorunlar)

Notebook tarafının IDE tarafına geri bildirimi **[`FINDINGS.md`](FINDINGS.md)** dosyasındadır. Her fazdan önce okunmalıdır.

## İçerik

| Notebook | Gerektirdiği faz | Konu |
|---|---|---|
| [`00_veri_kesfi.ipynb`](00_veri_kesfi.ipynb) | Faz 0 (yalnızca `data/raw/`) | Ham veri doğrulaması; `match_mag_limit`, `min_angle_deg`, `invariant_tol` ön analizi; eksen dışı bozulma ve yeniden merkezleme |
| [`01_eslestirme_saglamlik.ipynb`](01_eslestirme_saglamlik.ipynb) | Faz 2 | Puan formülü teşhisi, HANDOFF §7 önerilerinin karşılaştırması, ön doğrulama yarıçapı, Kraliçe sınırı. `core.matching` iç fonksiyonlarını kullanır; çalışması yaklaşık 3 dakika sürer. |
| [`02_tespit_ayari.ipynb`](02_tespit_ayari.ipynb) | Faz 3–4 | Uçtan uca kaybın kaynağı (sıcak pikseller, gürültü lekeleri), düzeltmelerin karşılaştırması, eşik yöntemleri, ara adım görselleri. Görüntüleri `data/synthetic/nb02/` altına yazar; Linux'ta 2 işçiyle yaklaşık 8 dakika sürer. |
| [`03_gercek_gokyuzu.ipynb`](03_gercek_gokyuzu.ipynb) | Faz 6 | HYG'den üretilen gerçek gökyüzüyle test: kaybın adımı, `top_n` / `recenter_top_k` / `min_inliers`, simüle edilmiş 12 MP telefon fotoğrafları, eşik çöküşü, kaç yıldız görünmeli. `data/raw/hygdata_v41.csv` gerekir; 2 işçiyle yaklaşık 25 dakika sürer. |
| [`04_degerlendirme.ipynb`](04_degerlendirme.ipynb) | Son hal | Rapor sayıları ve grafikleri: sentetik karışıklık matrisi ve hata incelemesi, Faz 6 ile adil karşılaştırma, simüle telefon fotoğrafı, 35 gerçek fotoğraf, sınırlar. `results/*.csv` ve `data/raw/hygdata_v41.csv` gerekir; 2 işçiyle yaklaşık 8 dakika sürer. |

`figures/` klasöründeki görseller notebook'lar tarafından üretilir ve raporda doğrudan kullanılabilir. `04_portreler.jpg` ve `04_manzara.jpg` CC BY 4.0 fotoğraflar içerir; künyeleri görselin altında yazılı, kırpmayın.

`gokyuzu.py`: 03'teki telefon fotoğrafı simülasyonunun modül hali; 04 kullanıyor.

## Çalıştırma

Repo kökünden:

```bash
.venv/bin/pip install -r notebooks/requirements.txt
.venv/bin/python scripts/download_data.py      # data/raw/ boşsa
```

Ardından notebook'u VS Code'da açıp `.venv` çekirdeğini seç. 01, 02 ve 03 karşılaştırdıkları ayarları kendi içlerinde sabitliyor; `core` varsayılanları değişse de aynı sonucu verirler. Notebook'lar, kök dizini `pyproject.toml` dosyasını arayarak bulur; hangi klasörden açıldıkları önemli değil.
