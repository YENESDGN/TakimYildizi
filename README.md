# Takımyıldızı Tanıma Sistemi

Gece gökyüzü fotoğraflarındaki yıldızları klasik görüntü işleme yöntemleriyle (arka plan çıkarma, gürültü giderme, eşikleme, bağlantılı bileşen analizi) tespit eden ve ölçek/dönmeden bağımsız üçgen tabanlı eşleştirmeyle fotoğrafın hangi takımyıldızına ait olduğunu bulan sistem. Sayısal Görüntü İşleme dersi dönem projesi.

> Proje geliştirme aşamasında. Güncel durum: [docs/HANDOFF.md](docs/HANDOFF.md). Tam spesifikasyon: [docs/IDE_PROMPT.md](docs/IDE_PROMPT.md).

## Kurulum

Python ≥ 3.11 gerekir.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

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
