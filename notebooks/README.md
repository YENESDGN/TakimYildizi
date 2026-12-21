# notebooks/

**Bu klasör ayrı yönetiliyor.** IDE tarafı (core kütüphanesi, betikler, API, web) bu klasöre dosya eklemez ve buradaki dosyaları değiştirmez.

Notebook tarafı yalnızca şunlara bağlıdır:

- `core` paketinin public API'si (`pip install -e .` sonrası `import core`)
- `data/catalog.json`
- `results/` altındaki CSV ve `*_params.json` dosyaları
- `docs/HANDOFF.md` (tek bilgi kaynağı: API imzaları, parametreler, tarama aralıkları, bilinen sorunlar)
