# Takımyıldızı Tanıma Sistemi

Gece gökyüzü fotoğraflarındaki yıldızları klasik görüntü işleme yöntemleriyle (arka plan çıkarma, gürültü giderme, eşikleme, bağlantılı bileşen analizi) tespit eden ve ölçek/dönmeden bağımsız üçgen tabanlı eşleştirmeyle fotoğrafın hangi takımyıldızına ait olduğunu bulan sistem. Sayısal Görüntü İşleme dersi dönem projesi.

> Güncel durum ve ölçümler: [docs/HANDOFF.md](docs/HANDOFF.md). Tam spesifikasyon: [docs/IDE_PROMPT.md](docs/IDE_PROMPT.md).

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
2. Bir gece gökyüzü fotoğrafını (JPEG/PNG, ≤ 15 MB) sürükleyip bırakın. Fotoğrafınız yoksa `data/synthetic/` altındaki sentetik görselleri kullanabilirsiniz (`python scripts/make_synthetic.py` ile üretilir).
3. **Sonuç** sekmesi şunları gösterir:
   - Çizgileri çizilmiş fotoğraf; orijinal ile sonuç arasında geçiş yapılabilir.
   - Takımyıldızının adı ve güven çubuğu.
   - Puan dökümü ve ilk 3 aday.
4. **Ara adımlar** sekmesi işlem hattının görüntülerini sırayla gösterir: gri → arka plan → arka plan çıkarılmış → gürültü giderilmiş → eşik maskesi → bağlantılı bileşenler.
5. **Gelişmiş** panelinde eşik katsayısı `k_mad` değiştirilip aynı fotoğraf yeniden çalıştırılabilir.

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
python scripts/evaluate.py --set real                              # data/samples/real/labels.csv
```

## Testler

```bash
pytest
```

## Gerçek fotoğraflar

Kendi fotoğraflarınızı `data/samples/real/` altına koyup `labels.csv` dosyasına satır ekleyin:

```
filename,true_abbr,source,notes
orion_01.jpg,Ori,kendi çekimim,şehir ışığı var
bos_alan.jpg,none,kendi çekimim,takımyıldızı yok
```

## Veri kaynakları ve lisanslar

- [HYG Database](https://github.com/astronexus/HYG-Database) v4.1 — CC BY-SA 4.0
- [Stellarium](https://github.com/Stellarium/stellarium) v0.22.2 Batı kültürü takımyıldızı çizgileri — GPL-2.0-or-later
