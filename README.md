# Takımyıldızı Tanıma Sistemi

Gece gökyüzü fotoğraflarındaki yıldızları klasik görüntü işleme yöntemleriyle (arka plan çıkarma, gürültü giderme, eşikleme, bağlantılı bileşen analizi) tespit eden ve ölçek/dönmeden bağımsız üçgen tabanlı eşleştirmeyle fotoğrafın hangi takımyıldızına ait olduğunu bulan sistem. Sayısal Görüntü İşleme dersi dönem projesi.

> Güncel durum ve ölçümler: [docs/HANDOFF.md](docs/HANDOFF.md). Tam spesifikasyon: [docs/IDE_PROMPT.md](docs/IDE_PROMPT.md). Deneyler ve rapor grafikleri: [notebooks/](notebooks/README.md).

![On takımyıldızının gerçek fotoğrafları ve sistemin çizdiği çizgiler](notebooks/figures/04_portreler.jpg)

_Çizgiler sistemin çıktısıdır. Fotoğraflar: E. Slawik/NOIRLab/NSF/AURA/M. Zamani (CC BY 4.0)._

## Sonuçlar

| Sınav | Sonuç |
|---|---|
| Sentetik set (100 takımyıldızı + 20 boş alan) | %93 doğru, yanlış ad 0; boş alanların tamamı "tanınamadı" |
| Simüle telefon fotoğrafı (240 kare + 120 boş kare) | %93 doğru, yanlış ad 0; boş karelerin tamamı "tanınamadı" |
| Gerçek fotoğraf, takımyıldızı portresi | 10/10 doğru |
| Gerçek fotoğraf, katalogda olmayan takımyıldızları | 13/13 "tanınamadı" |
| Gerçek fotoğraf, çok geniş açılı manzara | 4/12 doğru, 8 "tanınamadı", yanlış ad 0 |

Kendi telefonumuzla çekilmiş fotoğraflarla henüz denenmedi. Ayrıntı ve sınırlar: [notebooks/04_degerlendirme.ipynb](notebooks/04_degerlendirme.ipynb) ve HANDOFF §7.

## Kurulum

Python ≥ 3.11 gerekir.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

## Hızlı başlangıç: demo

```bash
source .venv/bin/activate
uvicorn api.main:app            # http://127.0.0.1:8000/
```

1. Tarayıcıda `http://127.0.0.1:8000/` adresini açın.
2. Bir gece gökyüzü fotoğrafını (JPEG/PNG, ≤ 15 MB) sürükleyip bırakın. Fotoğrafınız yoksa `data/samples/real/` altındaki gerçek fotoğrafları kullanın: `portrait_ori.jpg` (Avcı) tanınır, `none_vela.jpg` katalogda olmadığı için "Tanınamadı" sonucunu gösterir.
3. **Sonuç** sekmesi şunları gösterir:
   - Çizgileri çizilmiş fotoğraf; orijinal ile sonuç arasında geçiş yapılabilir.
   - Takımyıldızının adı ve güven çubuğu.
   - Puan dökümü ve ilk 3 aday.
4. **Ara adımlar** sekmesi işlem hattının görüntülerini sırayla gösterir: gri → arka plan → arka plan çıkarılmış → gürültü giderilmiş → eşik maskesi → bağlantılı bileşenler.
5. **Gelişmiş ayarlar** panelinde eşik katsayısı `k_mad` değiştirilip aynı fotoğraf yeniden çalıştırılabilir.

API uç noktaları:
- `POST /api/recognize`
- `GET /api/constellations`
- `GET /api/health`

Etkileşimli API belgeleri `http://127.0.0.1:8000/docs` adresindedir.

## Veri indirme

```bash
python scripts/download_data.py          # data/raw/ altına HYG v4.1 + Stellarium çizgileri
python scripts/download_data.py --force  # yeniden indir
```

İndirilen her dosyanın URL'si, indirme tarihi ve sha256 özeti `data/raw/MANIFEST.json` dosyasına yazılır. Ham dosyalar git'e eklenmez.

## Katalog

```bash
python scripts/build_catalog.py                  # data/raw/ → data/catalog.json
python scripts/build_catalog.py --mag-limit 4.5  # eşleştirmede daha sönük yıldızlar da kullanılsın
```

`data/catalog.json` git'e eklidir; ham veri değişmedikçe yeniden üretmek gerekmez.

## Sentetik veri ve değerlendirme

```bash
python scripts/make_synthetic.py --n-per-class 10 --seed 0        # data/synthetic/
python scripts/evaluate.py --set synthetic --seed 0                # results/eval_synthetic.csv
python scripts/evaluate.py --set real                              # data/samples/real/labels.csv → results/eval_real.csv
```

## Testler

```bash
pytest
```

## Gerçek fotoğraflar

`data/samples/real/` altında 35 açık lisanslı fotoğraf var: 10 takımyıldızı portresi (`portrait_*`), katalogda olmayan 13 takımyıldızı (`none_*`) ve 12 çok geniş açılı manzara (`wide_*`). Her birinin künyesi, lisansı ve bağlantısı `labels.csv` dosyasında.

Kendi fotoğraflarınızı da aynı klasöre koyup `labels.csv` dosyasına satır ekleyin, sonra `python scripts/evaluate.py --set real` çalıştırın:

```
filename,true_abbr,source,notes
orion_01.jpg,Ori,kendi çekimim,şehir ışığı var
bos_alan.jpg,none,kendi çekimim,takımyıldızı yok
```

## Veri kaynakları ve lisanslar

- [HYG Database](https://github.com/astronexus/HYG-Database) v4.1 — CC BY-SA 4.0
- [Stellarium](https://github.com/Stellarium/stellarium) v0.22.2 Batı kültürü takımyıldızı çizgileri — GPL-2.0-or-later
- Gerçek fotoğraflar: [NOIRLab](https://noirlab.edu/public/copyright/) ve [ESO](https://www.eso.org/public/copyright/) — [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Repodaki kopyalar küçültülmüştür. Fotoğraf başına künye: `data/samples/real/labels.csv`. Raporda ya da sunumda kullanırken künyeyi görselin yanına yazın.
