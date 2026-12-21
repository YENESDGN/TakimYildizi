# Notebook bulguları — IDE tarafı için öneriler

_Son güncelleme: 2026-12-21 (Faz 2 sonrası) · Kaynaklar: [`00_veri_kesfi.ipynb`](00_veri_kesfi.ipynb), [`01_eslestirme_saglamlik.ipynb`](01_eslestirme_saglamlik.ipynb)_

Bu dosya notebook tarafının IDE tarafına geri bildirimidir. Bir faza başlamadan önce okunmalı. "Onay gerekir" olarak işaretlenen maddeler kullanıcı onaylamadan uygulanmaz.

---

## Faz 2 değerlendirmesi — puan formülü (notebook 01)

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

### Önerilen değişiklikler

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

Önerilen yapılandırmada boş alan yanlış pozitiflerinin **hepsi** Kraliçe'den geliyor (400 boş alanda 19). Bunun sebebi şu:
- 5 yıldızlı şablondan sentetik üreteç %20'yi parlaklıktan bağımsız sildiği için çoğu zaman geriye 4 yıldız kalıyor.
- 4 yıldız, bir üçgen artı tek bir doğrulama demek; tesadüften zor ayrılıyor.

"En az 2 bağımsız eşleşme" kapısı yanlış pozitifleri sıfırlıyor ama sentetik testte Kraliçe'yi tamamen tanınamaz hale getiriyor. **Şimdilik önerilmiyor.**

Gerçek fotoğrafta Kraliçe'nin 5 yıldızının hepsi 3,4 kadirden parlak ve rastgele düşmez. Faz 3'te sentetik üretece "önce sönük yıldızlar düşer" seçeneği (örneğin `drop_mode="faintest"`) eklenirse bu karar yeniden ölçülebilir. Bu bir spesifikasyon eklemesi, **onay gerekir.**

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

## Notebook tarafında sıradakiler

- **Faz 3 sonrası — `02_tespit_ayari.ipynb`:** MAD, Otsu ve adaptif eşik karşılaştırması; `k_mad` ve arka plan çekirdeği taraması; ara adım görselleri. Önerilen puan yapılandırması uygulandıysa, `render_star_field` görüntüleriyle uçtan uca yeniden ölçüm.
- **Faz 4 sonrası — `03_degerlendirme.ipynb`:** `results/*.csv` üzerinden karışıklık matrisi, rapor grafikleri ve hata örnekleri.
