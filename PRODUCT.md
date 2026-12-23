# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- Birincil: dijital görüntü işleme dersinin öğretim elemanı ve dersi değerlendiren jüri; proje sunumunda canlı demo izler. (çıkarım: depo bir dönem projesi)
- Proje ekibi: kendi gece gökyüzü fotoğraflarını yükleyip sonucu ve ara adımları kontrol eder, `k_mad` eşiğini ayarlar.
- Kullanım anı: masaüstü tarayıcı, çoğunlukla projektör ya da ekran paylaşımı; tek oturumda birkaç fotoğraf denenir. (çıkarım)

## Product Purpose
Bir gece gökyüzü fotoğrafındaki takımyıldızını klasik görüntü işlemeyle (derin öğrenme yok) tanır: yıldızları tespit eder, üçgen değişmezleriyle katalogla eşleştirir, takımyıldızı çizgilerini fotoğrafın üzerine çizer. Başarı: sonuç ve güven bir bakışta okunur; işlem hattının her ara adımı (gri → arka plan → çıkarma → gürültü giderme → maske → bileşenler) görülebilir ve açıklanabilir.

## Positioning
Kara kutu değil: her kararın gerekçesi (puan terimleri, eşik, aday puanları, ara görüntüler) arayüzde görünür. Tanıyamadığında bunu nedeniyle birlikte söyler.

## Operating Context
- Yerel demo: `uvicorn api.main:app`; FastAPI `web/` klasörünü statik sunar.
- Örnek görüntüler: `data/samples/real/` (35 gerçek fotoğraf, NOIRLab ve ESO, CC BY 4.0), `data/synthetic/*.png` (sentetik, betikle üretilir).

## Capabilities and Constraints
- API: `GET /api/health`, `GET /api/constellations`, `POST /api/recognize` (multipart: `file`, `debug`, `k_mad`). Yanıt alanları `docs/HANDOFF.md`'de.
- JPEG/PNG, en fazla 15 MB; hata kodları 415/413/400/422.
- Durumlar: boş, yükleniyor, tanındı, tanınamadı, hata; ara adımlar istenmediyse ayrı durum.
- Çerçevesiz vanilla HTML/CSS/JS; derleme adımı yok; harici CDN'e bağımlılık olmamalı (çıkarım: yerel demo çevrimdışı da çalışmalı).
- Tüm arayüz metinleri Türkçe. Görüntü üzerindeki etiketler OpenCV Hershey yazı tipi nedeniyle ASCII.

## Evidence on Hand
- 120 sentetik test görüntüsü (`data/synthetic/`), değerlendirme sonuçları `results/eval_synthetic.csv`.
- 35 gerçek fotoğraf (`data/samples/real/`, künyeler `labels.csv`), sonuçları `results/eval_real.csv`: portre 10/10, katalog dışı 13/13 "tanınamadı", geniş açı manzara 4/12.
- Ekibin kendi çektiği telefon fotoğrafı yok; varmış gibi gösterilmemeli.

## Product Principles
1. Şeffaflık: her sonuç gerekçesiyle birlikte gösterilir.
2. Ara adımlar dersin özüdür; sonuç kadar kolay bulunur.
3. "Tanınamadı" bir hata değil, dürüst bir sonuçtur ve ayrı görünür.
4. Sadelik: tek ekran, tek iş akışı.

## Accessibility & Inclusion
- Klavye ile yükleme ve sekme gezintisi; WCAG AA kontrast (projektörde okunabilirlik). (çıkarım)
