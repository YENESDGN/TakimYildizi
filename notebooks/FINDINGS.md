# Notebook bulguları — IDE tarafı için öneriler

_Son güncelleme: 2026-12-23 (bütün öneriler uygulandı, son değerlendirme) · Kaynaklar: [`00_veri_kesfi.ipynb`](00_veri_kesfi.ipynb), [`01_eslestirme_saglamlik.ipynb`](01_eslestirme_saglamlik.ipynb), [`02_tespit_ayari.ipynb`](02_tespit_ayari.ipynb), [`03_gercek_gokyuzu.ipynb`](03_gercek_gokyuzu.ipynb), [`04_degerlendirme.ipynb`](04_degerlendirme.ipynb)_

Bu dosya notebook tarafının IDE tarafına geri bildirimidir. **Açık öneri kalmadı.** Aşağısı, kararların neden alındığının kaydıdır.

---

## Son değerlendirme (notebook 04, 2026-12-23)

| Sınav | Faz 6 ayarları | Son hal |
|---|---|---|
| Sentetik set, `maglimit`: ilk tahmin doğru | 0.87 | **0.93** |
| Sentetik set, `random` (eski senaryo) | 0.76 | **0.84** |
| Simüle telefon fotoğrafı (240): doğru / yanlış | 0.625 / 0.029 | **0.929 / 0** |
| Simüle boş kare (120): "tanınamadı" | 0.892 | **1.000** |
| Doğru sonuçta medyan güven (simüle) | 0.72 | **0.94** |

Gerçek fotoğraflar (son hal): portre 10/10, katalog dışı 13/13 "tanınamadı", geniş açı manzara 4/12; hiçbirinde yanlış ad yok. Sınırlar notebook 04, bölüm 4'te.

---

## Uygulandı (2026-12-23, IDE_PROMPT §13.8–13.11)

### 1. Kraliçe kararı: A — onaylandı (kullanıcı, 2026-12-22)

- `ScoreParams.min_inliers`: 4 → **5**.
- `make_point_set`: yeni `drop_mode="maglimit"` ve yeni anahtar kelime argümanı `mag_limit_range=(3.5, 4.5)`. Her çağrıda `L = rng.uniform(*mag_limit_range)` çekilir, `mag > L` olan şablon yıldızları düşer, `drop_frac` yok sayılır. `truth["mag_limit"]` L değerini taşır (diğer modlarda `None`). Varsayılan `drop_mode` "random" kalır.
- `scripts/make_synthetic.py`: `--drop-mode` seçeneklerine `maglimit` eklenir ve **bu betikte varsayılan olur**. Aksi halde her görüntüde Kraliçe'nin bir yıldızı silinir ve `evaluate.py`'de Kraliçe 0 çıkar (ölçüldü: top-1 0,84).
- `scripts/evaluate.py`, `_ensure_synthetic`: önceki seti yeniden kullanırken yalnızca `seed` ve `n_per_class` karşılaştırılıyor. `drop_mode` da karşılaştırılmalı; yoksa `data/synthetic/` altındaki eski görüntüler sessizce kullanılır.
- Testler: `test_top1_accuracy_point_sets` ve `test_true_inliers_found_by_verification`, `drop_mode="maglimit"` ile koşar. İkincisi de gerekli, çünkü rastgele eksiltmede Kraliçe 4 yıldıza düşüyor ve eşleşme listesi boş dönüyor.

### 2. Tespit düzeltmesi — onaylandı (kullanıcı, 2026-12-23)

İkisi birlikte uygulanmalı. **Medyan filtre tek başına eklenmemeli:** arka planı düzleştirdiği için gürültü tahminini sıfıra yaklaştırıyor ve `test_gray_and_16bit_input` kırılıyor.

- **a. Gürültü alt sınırı.** Yeni `DetectionParams` alanı `min_noise_sigma: float = 0.3` (gri seviye). MAD eşiği `med + k_mad * max(1.4826 * mad, min_noise_sigma)` olur. `mad == 0` özel durumuna gerek kalmaz; yalnızca eşik medyana eşit çıkarsa (alt sınır 0 verilirse) bugünkü `eps` koruması kalır.
- **b. Sıcak piksel ayıklama.** Yeni `DetectionParams` alanı `hot_pixel_median_ksize: int = 3` (0 = kapalı). Gri görüntüye, **küçültmeden önce, orijinal çözünürlükte** `medianBlur`. Debug çıktısındaki `gray` bu filtreden sonraki görüntüdür.

### 3. Varsayılan değerler (spesifikasyon değişikliği değil)

| Parametre | Önce | Şimdi |
|---|---|---|
| `DetectionParams.top_n` | 25 | **40** |
| `MatchParams.recenter_top_k` | 3 | **20** |
| `DetectionParams.k_mad` | 4.0 | **5.0** |

`min_score` 0,77 kalıyor: gerçek gökyüzü setinde 0,65–0,80 arası aynı sonucu veriyor.

### Beklenen sonuç

Üç madde geçici bir kopyada birlikte uygulanıp ölçüldü (repoya yazılmadı):
- 74 testin hepsi geçiyor. Yukarıdaki iki test senaryosu ve `test_spec_defaults`'taki değerler dışında testlere dokunmak gerekmedi. Test süresi yaklaşık 40 saniyeden 90 saniyeye çıkıyor.
- Nokta kümesi testi: top-1 0,980, boş alanda "tanınamadı" 1,000.
- `evaluate.py` (seed 0, sınıf başına 10): top-1 0,930, emin ama yanlış 0, boş alanda "tanınamadı" 1,000. Büyükayı 0,70 ile en zayıf sınıf.
- Simüle edilmiş 12 MP telefon fotoğrafları (03 notebook'u): doğru tanıma 0,588 → **0,871**, yanlış tanıma %4,2 → 0. Boş karelerde yanlış tanıma 60 karede 6'dan 0'a iniyor; ek ölçümlerde 100 boş karede 3 yanlış çıktı, yani oran sıfır değil.
- Tanıma adımı görüntü başına yaklaşık 0,07 s'den 0,3 s'ye çıkıyor.

Uygulandı; `results/` ve HANDOFF güncel.

### 4. Gerçek fotoğrafların gösterdiği son sorun (§13.11)

Notebook tarafı "projeyi bitir" yetkisiyle uyguladı.

- **Belirti:** İlk gerçek fotoğraf denemesinde Akrep portresi "tanınamadı" çıktı ve Avcı'nın güveni %14'te kaldı. İkisinin de nedeni Kraliçe'ydi: şablonu 5 yıldızlı olduğu için 3–4 yıldızla bile S = 0,89 alabiliyor. Bu aday kabul edilemez, ama birinci sırada kaldığı için doğru adayı engelliyor ya da güven farkını küçültüyordu.
- **Çözüm:** (a) kabul edilebilir adaylar önde sıralanıyor; (b) en fazla 5 yıldızlı şablonun eşiği 0,88; (c) güven farkı yalnız yeterli eşleşmesi olan rakiplere, her birinin kendi eşiğine göre hesaplanıyor.
- **(b) neden gerekli:** (a) tek başına boş karelerde Kraliçe yanlışlarını artırıyor (ayrı sette 240 boş karede 9 → 19). 0,88 ile 3'e iniyor ve kalan üçü Çoban.
- **Eşik nasıl seçildi:** 360 simüle fotoğraflık geliştirme setinde beş yıldızı da eşleşen rastlantı Kraliçeleri en fazla 0,876 aldı (104 örnek), gerçeklerin medyanı 0,985. 0,82–0,92 arası aynı sonucu veriyor. Sonra ayrı bir 480 fotoğraflık sette bir kez sınandı.
- **Gerçek fotoğrafta karşılığı:** Yelken (Vela) karesinde Kraliçe 0,80 aldı. Eski eşikle yanlış tanınacaktı; şimdi "tanınamadı".

---

## Faz 6 sonrası — gerçek gökyüzü testi (notebook 03)

**Neden:** Sentetik testler kadraja takımyıldızını ve %30 rastgele nokta koyuyor. Gerçek fotoğrafta komşu takımyıldızlarının bütün yıldızları da var: Avcı'yı gören bir ana kamera karesinde sentetik testte 11 nokta, gerçek gökyüzünde 4,5 kadire kadar 111 yıldız. Bu test HYG'deki bütün yıldızları gerçek yerlerine koyuyor ve telefon kamerasının görüş açısını kullanıyor.

**Nokta düzeyi** (400 takımyıldızı karesi, 200 boş kare):

| `top_n` | `recenter_top_k` | `min_inliers` | doğru | yanlış | boş karede tanınamadı |
|---|---|---|---|---|---|
| 25 | 3 | 4 (şimdi) | 0.825 | 0.035 | 0.915 |
| 25 | 3 | 5 (yalnız A) | 0.815 | 0.010 | 0.990 |
| 40 | 20 | 4 | 0.968 | 0.010 | 0.755 |
| **40** | **20** | **5** | **0.962** | **0.000** | **0.965** |

- Kayıp ana kamerada ve son adımda: doğru hipotez %94–95 oranında üretiliyor, ama ilk 3 hipotez arasına giremediği için %62–66'ya düşüyor.
- **A bu ayarlarla zorunlu:** `min_inliers = 4`, 200 boş karenin 49'unda yanlış tanıma üretiyor (48'i Kraliçe). 5 ile 7'ye iniyor.
- **Düzeltme:** Daha önce A'nın Kraliçe yanlışlarını tamamen bitirdiğini yazmıştım. Bu yalnızca seyrek sentetik alanlarda doğru. Gerçek gökyüzünde boş karelerin %3,5'inde Kraliçe yanlışı kalıyor.

**Görüntü düzeyi** (12 MP, JPEG; 240 takımyıldızı karesi, 60 boş kare):

| Ayar | gece modu | siyah gökyüzü | ham benzeri | hepsi |
|---|---|---|---|---|
| şimdi | 0.700 | 0.388 | 0.675 | 0.588 |
| + A, medyan, `k_mad` 5 | 0.675 | 0.400 | 0.700 | 0.592 |
| + gürültü alt sınırı | 0.700 | 0.775 | 0.700 | 0.725 |
| **+ 40 yıldız, 20 hipotez (öneri)** | **0.838** | **0.962** | **0.812** | **0.871** |
| öneri, medyan yok | 0.850 | 0.962 | 0.788 | 0.867 |
| öneri, medyan küçültmeden sonra | 0.712 | 0.862 | 0.762 | 0.779 |

- **Eşik çöküşü bugünkü kodda da var.** Arka plan çok pürüzsüzse MAD sıfıra iniyor, eşik medyana yapışıyor ve yıldızlar dev lekelere karışıp eleniyor. Alt sınır 0,3, 8 bitlik yuvarlama hatasının standart sapmasından geliyor ($1/\sqrt{12} \approx 0{,}29$).
- **Medyan filtrenin katkısı sınırlı ama gerçek:** yalnızca gürültülü ve sıcak pikselli fotoğraflarda işe yarıyor (ayrı ölçümde aynı 200 karede 0,705 → 0,780). Pürüzsüz fotoğraflarda etkisi yok.
- **Az yıldız görünen fotoğraf tanınmıyor:** 20'den fazla yıldız tespit edilince doğru tanıma 0,96–0,97, 20 ve altında 0,49. Arayüz, 20'den az yıldız bulunduğunda "daha uzun pozlayın" gibi bir ipucu gösterebilir (öneri, zorunlu değil).
- **Sınırlar:** ağaç, bina, bulut, Ay ve renk simüle edilmedi. Gerçek fotoğraflarla doğrulanmadı.

## Faz 3–4 değerlendirmesi — yıldız tespiti (notebook 02)

**Teşhis.** Uçtan uca top-1'in 0,76'da kalmasının sebebi tespit:
- Sentetik bir takımyıldızı görüntüsünde yaklaşık 11 gerçek kaynak var, `top_n` ise 25. Boş kalan yerleri sıcak pikseller ve k_mad 4'te gürültü lekeleri dolduruyor. Bu sahte noktalar eşleştiriciye yoğun alan gibi görünüyor.
- Gauss gürültü giderme tek piksellik sıçramayı birkaç piksele yayıyor, bu yüzden `min_area = 2` onu elemiyor (notebook 02, bölüm 2'deki görsel).
- k_mad'i tek başına artırmak işe yaramıyor: sıcak pikseller parlak.
- **Not:** `evaluate.py`'deki precision, sentetik görüntülerde yapısal olarak sınırlı (gerçek kaynak sayısı < `top_n`). Tek başına değil, top-1 ile birlikte okunmalı.

**Karşılaştırma** (160 sahne: 10 × 12 takımyıldızı + 40 boş alan; 30 sıcak piksel; güncel `MatchParams`):

| Varyant | top-1 | precision | parlak recall | boş alanda tanınamadı |
|---|---|---|---|---|
| varsayılan (k_mad 4) | 0.758 | 0.438 | 0.998 | 0.925 |
| k_mad 5 | 0.733 | 0.438 | 0.998 | 0.900 |
| median 3×3 + k_mad 4 | 0.817 | 0.525 | 0.998 | 0.900 |
| **median 3×3 + k_mad 5** | **0.917** | 0.984 | 0.998 | **0.950** |
| keskinlik filtresi 0.5 + k_mad 5 | 0.917 | 1.000 | 0.998 | 0.950 |
| min_area 15 | 0.858 | 0.798 | 0.998 | 1.000 |
| *referans: sıcak pikselsiz, k_mad 5* | 0.917 | 0.993 | 0.998 | 0.950 |

Keskin PSF'li sette (σ 0,6–1,0 px) median 3×3 + k_mad 5 ve keskinlik filtresi aynı sonucu veriyor (0,917), yıldız kaybı yok. Eşik yöntemlerinde MAD en iyisi; Otsu recall 0,56, adaptif (c = −5) MAD ile aynı.

### Önerilen değişiklikler (güncel hali yukarıda: Uygulanacaklar 2 ve 3)

| # | Değişiklik | Tür | Öneri |
|---|---|---|---|
| 1 | Sıcak piksel ayıklama | **algoritma adımı — onay gerekir** | Gri görüntüye, **küçültmeden önce, orijinal çözünürlükte** 3×3 medyan filtre. Yeni `DetectionParams` alanı: `hot_pixel_median_ksize: int = 3` (0 = kapalı). Debug çıktısındaki `gray` bu filtreden sonraki görüntü olur. |
| 2 | `k_mad` | varsayılan | 4.0 → **5.0** |
| — | `threshold_method`, `adaptive_c` | — | değişmiyor (`mad`, −5) |

**Neden median, neden orijinal çözünürlük?**
- Median 3×3 tuz-biber gürültüsüne karşı klasik yöntem; raporda da doğrudan anlatılabilir.
- Gerçek bir 12 MP fotoğraf çalışma çözünürlüğüne yaklaşık 0,4 oranında küçültülüyor. Küçültmeden sonra yıldızlar 1–2 piksele iniyor; o noktada uygulanan 3×3 median sönük yıldızları da silebilir. Tam çözünürlükte ise sıcak piksel tek piksel, yıldız birkaç piksel.
- Keskinlik filtresi sentetik sette aynı sonucu veriyor, ama çalışma çözünürlüğünde σ < 0,5 px olan gerçek yıldızları reddedebilir. Ayrıca yeni bir eşik parametresi getiriyor.

Bu bölüm yalnızca sentetik görüntülere dayanıyor. Gerçek gökyüzü testindeki katkısı daha küçük (yukarıya bakınız).

## Faz 2 sonrası — Kraliçe ve `min_inliers` (notebook 01, bölüm 10)

`drop_mode="faintest"` Kraliçe sorununu **çözmüyor**: %20 eksiltme 5 yıldızlı Kraliçe'den yine bir yıldız siliyor. Gerçek fotoğrafa daha yakın bir senaryo denendi: fotoğrafın sınır kadiri $L \sim U(3{,}5;\ 4{,}5)$, ondan sönük her yıldız siliniyor. Nokta kümesi düzeyinde, güncel varsayılanlarla (sınıf başına 20 pozitif, 300 boş alan):

| Eksiltme | min_inliers | top-1 | Kraliçe | boş alanda tanınamadı |
|---|---|---|---|---|
| random (spesifikasyon testi) | 4 | 0.975 | 0.90 | 0.947 (16 FP, hepsi Kraliçe) |
| random | 5 | 0.885 | 0.00 | 1.000 |
| kadir sınırı | 4 | 0.995 | 1.00 | 0.947 |
| kadir sınırı | 5 | **0.990** | **0.95** | **1.000** |

**Karar: A** (kullanıcı, 2026-12-22). Uygulama tanımı en üstte. Sunulan iki seçenek şunlardı:
- **A (seçildi):** `min_inliers = 5`. Spesifikasyon testi (`test_top1_accuracy_point_sets`) rastgele eksiltme yerine kadir sınırı senaryosuyla koşar. Bunun için `make_point_set`'e `drop_mode="maglimit"` ve `mag_limit_range=(3.5, 4.5)` eklenir. Sentetik boş alanlarda Kraliçe yanlış pozitifleri tamamen gidiyor, bedeli yok denecek kadar az (gerçek gökyüzünde %3,5'i kalıyor, yukarıya bakınız). Ancak bu, testi bazı açılardan kolaylaştıran bir senaryo değişikliği (parlak yıldızlar hiç düşmüyor); gerekçesi gerçekçilik.
- **B:** Her şey olduğu gibi kalır. Boş alanlarda yaklaşık %5 Kraliçe yanlış pozitifi kabul edilir.

## Faz 2 değerlendirmesi — puan formülü (notebook 01) — uygulandı (§13.6)

**Teşhis doğrulandı.** Eşleştirici doğru takımyıldızının adayını test setinde %98,5 oranında üretiyor; bunların %96,5'inde en az 4 eşleşme var. Kayıp puanlamada:
- En ayırt edici iki bilgi, ağırlıksız eşleşme oranı $n/M$ (doğru adayda ortalama 0,77, en iyi yanlış adayda 0,38) ve artık terimi (0,97'ye karşı 0,82).
- Parlaklık ağırlıklı oran `wi` bu farkı daraltıyor (0,77'ye karşı 0,56). Arcturus, Çoban'ın toplam ağırlığının %72'sini taşıyor.
- Oy terimi her boş alanda Büyükayı'ya 1,0 veriyor. Mevcut formülde boş alan yanlış pozitiflerinin en büyük kaynağı Büyükayı (400 boş alanda 60).

**Önerilerin karşılaştırması.** Eşikler eğitim setinde seçildi (seed 10; boş alanda "tanınamadı" ≥ %95). Sonuçlar ayrı test setinde (seed 20; 400 pozitif, 400 boş alan) ölçüldü. `r_frac_coarse` 0.15.

| Varyant | test top-1 | boş alanda tanınamadı | zor top-1* | 25° eksen top-1 |
|---|---|---|---|---|
| V0 mevcut (eşik 0.5) | 0.853 | 0.615 | 0.410 | 0.745 |
| V0 mevcut (eşik eğitimde seçildi) | 0.807 | 0.943 | 0.310 | 0.670 |
| Öneri 1: yalnız ağırlık (en iyi: 0.1/0.7/0.1/0.1) | 0.890 | 0.958 | 0.427 | 0.795 |
| Öneri 2: oy / katalog üçgeni sayısı | 0.765 | 0.940 | 0.277 | 0.590 |
| Öneri 3: bağımsız doğrulama | **0.950** | 0.935 | 0.480 | 0.850 |
| Öneri 4: yalnız anlamlılık (−log P) | 0.845 | 0.965 | 0.467 | 0.830 |
| **A: $n/M$ + artık + ρ, oy yok** | 0.938 | **0.960** | 0.467 | **0.855** |

\* zor: %30 eksik, %100 sahte, 1 px gürültü (yoğun alan).

Öneri 3 ile A arasındaki fark örnekleme hatası içinde (400 pozitifte yaklaşık ±0,012). A tek satırlık bir değişiklik; öneri 3 ise hipotezin köşe bilgisinin puanlamaya taşınmasını gerektiriyor. **A öneriliyor.**

**Yoğun alanda ikinci darboğaz: ön doğrulama yarıçapı.** 00 notebook'unda önerdiğim `r_frac_coarse = 0.15`, yoğun alanlarda tesadüfi yıldızları ödüllendiriyor; doğru hipotez yeniden merkezlenecek ilk 3'e giremiyor. **Bu öneriyi 0.08 olarak düzeltiyorum.**
- Zor sette kâhin sınırı (doğru adayda en az 4 eşleşme) 0,837'den 0,893'e çıkıyor.
- A ile top-1 0,467'den 0,707'ye çıkıyor.
- Test seti aynı kalıyor (0,938 → 0,932). 25° eksendeki fark (0,855 → 0,825) örnekleme hatası düzeyinde.

### Önerilen değişiklikler (uygulandı, §13.6)

| # | Değişiklik | Tür | Mevcut | Öneri |
|---|---|---|---|---|
| 1 | Puanın 1. terimi | **formül — onay gerekir** | $\sum_{eşleşen} p_i / \sum p_i$ (parlaklık ağırlıklı) | $n/M$: eşleşen şablon yıldızı / eşleştirmeye giren şablon yıldızı |
| 2 | `w_inliers`, `w_residual`, `w_brightness`, `w_votes` | varsayılan | 0.4, 0.2, 0.2, 0.2 | **0.4, 0.5, 0.1, 0.0** |
| 3 | `min_score` | varsayılan | 0.5 | **0.77** |
| 4 | `r_frac_coarse` | varsayılan | 0.15 | **0.08** |
| — | `min_inliers`, diğerleri | — | — | değişmiyor |

Hepsi birlikte uygulandığında test setinde (seed 20) beklenen sonuçlar:
- top-1 0,932, boş alanda "tanınamadı" 0,953.
- Pozitiflerde **emin ama yanlış sonuç yok**; 400 pozitifteki 27 hatanın hepsi "tanınamadı".
- Zor sette 0,707, 25° eksende 0,825.

`test_top1_accuracy_point_sets` (seed 0, sınıf başına 20) hedefi büyük olasılıkla geçer; testi gevşetmek gerekmez.

**Uygulama notları:**
- `breakdown["weighted_inliers"]` anahtarı sözleşmede duruyor; değeri $n/M$ olur. İstenirse ham `n_inliers / M` ayrıca eklenebilir. Anahtar adının değişip değişmeyeceği kullanıcı kararı.
- `brightness_weights` fonksiyonu 1. terimde artık kullanılmaz; ρ terimi parlaklık bilgisini taşımaya devam ediyor.
- `w_votes = 0` ile oy hesabı puana girmez, ama hipotez sayımında kullanılmaya devam eder.
- Takımyıldızı bazında bir bedel var: Büyükayı 0,95'ten 0,85'e düşüyor (oy desteği gidiyor, geniş şablonun bir kısmı kare dışına taşıyor). Hataların hepsi "tanınamadı" türünde.

### Bilinen sınır: Kraliçe

Güncel durum için yukarıdaki "Faz 2 sonrası — Kraliçe ve `min_inliers`" bölümüne bakınız.

## Faz 1 doğrulaması (notebook 00, bölüm 11)

Faz 1 çıktısı notebook tarafında doğrulandı, düzeltme gerekmiyor:
- `catalog.json` koordinatları keşif hesaplarıyla en fazla 5·10⁻⁷° farklı. Bu fark JSON'daki yuvarlamadan geliyor. Yıldız ve m ≤ 4 sayıları birebir aynı.
- `gnomonic_project` / `gnomonic_unproject` gidiş-dönüşü makine hassasiyetinde (10⁻¹³°) tutarlı.
- Avcı çapraz çarpımı 108,5, yani el yönelimi doğru.
- `Constellation.project` ve `gnomonic_unproject` ile yeniden merkezleme beklenen sonucu veriyor: 2 adımla 20° eksen kaymasında artık hata çapın %0,11'inin, 30° kaymada %1,4'ünün altında.
- `ScoreParams` ağırlıklarının adlandırılmış alanlara ayrılması notebook tarafı için uygun. Taramalarda notebook ağırlıkların toplamını hep 1 tutacak; bu yüzden `min_score` eşiğinin ölçeği değişmiyor ve IDE tarafında ek bir değişiklik gerekmiyor.

## Faz 2 için açık noktalar — kapandı

- `invariant_tol` = 0.02 onaylandı (§13.5).
- `min_side_px` birimi `recognize(..., scale=1.0)` ile çözüldü (§13.3).

## Faz 1 (katalog) için — uygulandı

- **Ham veri doğrulandı.** İki dosyanın sha256 değeri `MANIFEST.json` ile uyuşuyor. 10 şablondaki bütün HIP numaraları HYG'de bulunuyor, HYG `con` değerleri takımyıldızlarıyla tutarlı ve şablonlar arasında ortak yıldız yok.
- **İzdüşüm konvansiyonu doğru.** $x=-\xi,\ y=-\eta$ ile Avcı için $(\text{Bel}-\text{Bet}) \times (\text{Rig}-\text{Bet}) = 108{,}5 > 0$ çıkıyor. El yönelimi testi bu işareti beklemeli.
- **`match_mag_limit = 4.0` uygun.** m ≤ 4,0 olan yıldız sayıları: Ori 10, UMa 17, Cas 5, Cyg 9, Leo 9, Sco 12, Gem 12, Tau 10, Per 10, Boo 8.
- **Kraliçe (Cas) yalnızca 5 yıldızdan oluşuyor.** `min_inliers = 4` ile yanlış pozitife en yatkın şablon bu. Faz 2'den sonra notebook'ta boş alan testinde ayrıca ölçülecek.
- **Uygulandı:** `catalog.json` içindeki her yıldıza `ra_deg` ve `dec_deg` alanları eklendi (öneri 1'in gereği).

## Faz 2 (eşleştirme) için — varsayılan değer önerileri (spesifikasyon değişikliği değil)

| Parametre | Spesifikasyon | Öneri | Gerekçe |
|---|---|---|---|
| `invariant_tol` | 0.015 | **0.02** | Şablon 300 px çapta ve konum hatası 1 px iken, doğru üçgenlerin %95'i 0,026'ya kadar kayıyor. Kayma σ/D oranına bağlı. |
| `min_angle_deg` | 10 | 10 (aynen kalsın) | 10° üzerindeki üçgenlerde 2 px gürültüde bile yönelim hiç dönmedi. 5–10° aralığında bazı üçgenlerde dönme oranı %20'yi aşıyor. |
| `w4` (oy) | 0.2 | şimdilik 0.2 | Üçgenler takımyıldızlarını tek başına ayırt etmiyor: farklı takımyıldızlarının üçgenleri arasındaki en yakın mesafe medyanda 0,006–0,008. Ağırlık Faz 2'den sonra notebook'ta ayarlanacak. |

Maliyet notu: `invariant_tol = 0.02` ile rastgele 25 noktalı bir görüntü yaklaşık 12 bin ham eşleşme üretiyor. Takımyıldızı başına `max_hypotheses = 300` sınırı bunu en fazla 3 bin doğrulamaya indiriyor.

## Spesifikasyon değişikliği önerileri — onaylandı (IDE_PROMPT §13, 2026-12-21)

### 1. Yeniden merkezleme ile doğrulama (önemli)

**Sorun:** Telefon kameraları rektilineer çalışır, yani fotoğraf optik eksene göre yapılmış bir gnomonik izdüşümdür. Takımyıldızı fotoğrafın merkezinde değilse, şablonla fotoğraf arasındaki ilişki benzerlik dönüşümü değil homografidir. Optik eksen kaydıkça en iyi benzerlik uyumunun maksimum artık hatası (takımyıldızı çapına oranla) şöyle:

| Eksen kayması | 10° | 20° | 30° |
|---|---|---|---|
| En kötü takımyıldızı (Aslan) | %6,4 | %14,9 | %25,3 |
| Aralık (10 takımyıldızı) | %1,2–6,4 | %2,6–14,9 | %5,5–25,3 |

Spesifikasyondaki `r_frac = 0.04` ile bu durum, merkez dışındaki takımyıldızlarının çoğu zaman kaçırılması demek. Afin dönüşüm durumu pek düzeltmiyor. Homografi hatayı sıfırlıyor, ama 8 serbestlik derecesiyle 4–5 noktaya her zaman uyduğu için yanlış pozitif riski yüksek.

**Öneri:** Benzerlik dönüşümü (4 serbestlik derecesi) korunur, ama şablon optik eksene göre yeniden izdüşürülür:

1. **Ön doğrulama (bütün hipotezler, ucuz):** Hipotezden benzerlik dönüşümünü kur. Geniş yarıçapla (`r_frac_coarse`) ön eşleşmeleri say. İlk önerim 0.15'ti; Faz 2 değerlendirmesinden sonra **0.08** olarak düzeltildi (yukarıya bakınız).
2. **Yeniden merkezleme (takımyıldızı başına en iyi `k` hipotez, yaklaşık 3):**
   - Dönüşümün tersiyle görüntü merkezini şablon düzlemine taşı, ters gnomonik izdüşümle gökyüzü koordinatı $(\alpha_c, \delta_c)$'yi bul.
   - Şablon yıldızlarını bu noktaya göre yeniden izdüşür ve benzerlik dönüşümünü yeniden kestir.
   - Bunu `recenter_iters` kez tekrarla (varsayılan 2).
3. **Son doğrulama:** Spesifikasyondaki dar yarıçapla (`r_frac = 0.04`) eşleşmeleri ve puanı hesapla.

**Simülasyonda etkisi** (maks. artık / çap):

| Eksen kayması | Yalnız benzerlik | 1 adım | 2 adım |
|---|---|---|---|
| 10° | ≤ %6,4 | ≤ %0,17 | ≤ %0,01 |
| 20° | ≤ %14,9 | ≤ %0,95 | ≤ %0,11 |
| 30° | ≤ %25,3 | ≤ %6,1 | ≤ %1,4 |

**Gerekenler:**
- `catalog.json`: her yıldıza `ra_deg` ve `dec_deg` alanları.
- `core/catalog.py`: ters gnomonik izdüşüm fonksiyonu (ileri izdüşümle aynı konvansiyonda).
- `MatchParams`: `r_frac_coarse`, `recenter_top_k`, `recenter_iters`.
- `MatchResult`: yeniden merkezleme noktası (`tangent_ra_deg`, `tangent_dec_deg`). `render.py` çizgileri aynı izdüşümle çizmeli; aksi halde `transform` tek başına yeterli olmaz. Bu bir public API eklemesi, HANDOFF değişiklik günlüğüne yazılmalı.

**Varsayım ve sınır:** Görüntü merkezi optik eksen kabul ediliyor. Kırpılmamış telefon fotoğraflarında bu doğru; kırpılmış görsellerde düzeltme kısmen çalışır.

### 2. `min_side_px` filtresi

Görüntü üçgenlerinde en kısa kenar, çalışma çözünürlüğünde `min_side_px` değerinin altındaysa (varsayılan 30, taranacak aralık 0–60) üçgen atılsın. 1 px gürültüde kenarı 40 px'in altındaki üçgenlerin değişmezi 0,04–0,10 kayıyor; bunlar doğru eşleşme üretmiyor, sadece işe yaramayan hipotez sayısını artırıyor. Bu filtre yalnızca görüntü tarafına uygulanır, katalog üçgenlerine uygulanmaz.

---

## Açık kalan

- **Kendi telefon fotoğrafımız yok.** Birkaç kare `data/samples/real/` altına, satırları `labels.csv`'ye eklenip `evaluate.py --set real` çalıştırıldığında bu boşluk kapanır. Doğru etiket için nova.astrometry.net kullanılabilir.
