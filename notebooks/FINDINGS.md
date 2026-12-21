# Notebook bulguları — IDE tarafı için öneriler

_Son güncelleme: 2026-12-21 · Kaynak: [`00_veri_kesfi.ipynb`](00_veri_kesfi.ipynb)_

Bu dosya notebook tarafının IDE tarafına geri bildirimidir. Bir faza başlamadan önce okunmalı. "Onay gerekir" olarak işaretlenen maddeler kullanıcı onaylamadan uygulanmaz.

---

## Faz 1 (katalog) için

- **Ham veri doğrulandı.** İki dosyanın sha256 değeri `MANIFEST.json` ile uyuşuyor. 10 şablondaki bütün HIP numaraları HYG'de bulunuyor, HYG `con` değerleri takımyıldızlarıyla tutarlı ve şablonlar arasında ortak yıldız yok.
- **İzdüşüm konvansiyonu doğru.** $x=-\xi,\ y=-\eta$ ile Avcı için $(\text{Bel}-\text{Bet}) \times (\text{Rig}-\text{Bet}) = 108{,}5 > 0$ çıkıyor. El yönelimi testi bu işareti beklemeli.
- **`match_mag_limit = 4.0` uygun.** m ≤ 4,0 olan yıldız sayıları: Ori 10, UMa 17, Cas 5, Cyg 9, Leo 9, Sco 12, Gem 12, Tau 10, Per 10, Boo 8.
- **Kraliçe (Cas) yalnızca 5 yıldızdan oluşuyor.** `min_inliers = 4` ile yanlış pozitife en yatkın şablon bu. Faz 2'den sonra notebook'ta boş alan testinde ayrıca ölçülecek.
- **Onay gerekir (aşağıdaki öneri 1 kabul edilirse):** `catalog.json` içindeki her yıldıza `ra_deg` ve `dec_deg` alanları eklenmeli. Faz 1'de eklemek, sonradan eklemekten çok daha ucuz.

## Faz 2 (eşleştirme) için — varsayılan değer önerileri (spesifikasyon değişikliği değil)

| Parametre | Spesifikasyon | Öneri | Gerekçe |
|---|---|---|---|
| `invariant_tol` | 0.015 | **0.02** | Şablon 300 px çapta ve konum hatası 1 px iken, doğru üçgenlerin %95'i 0,026'ya kadar kayıyor. Kayma σ/D oranına bağlı. |
| `min_angle_deg` | 10 | 10 (aynen kalsın) | 10° üzerindeki üçgenlerde 2 px gürültüde bile yönelim hiç dönmedi. 5–10° aralığında bazı üçgenlerde dönme oranı %20'yi aşıyor. |
| `w4` (oy) | 0.2 | şimdilik 0.2 | Üçgenler takımyıldızlarını tek başına ayırt etmiyor: farklı takımyıldızlarının üçgenleri arasındaki en yakın mesafe medyanda 0,006–0,008. Ağırlık Faz 2'den sonra notebook'ta ayarlanacak. |

Maliyet notu: `invariant_tol = 0.02` ile rastgele 25 noktalı bir görüntü yaklaşık 12 bin ham eşleşme üretiyor. Takımyıldızı başına `max_hypotheses = 300` sınırı bunu en fazla 3 bin doğrulamaya indiriyor.

## Spesifikasyon değişikliği önerileri — onay gerekir

### 1. Yeniden merkezleme ile doğrulama (önemli)

**Sorun:** Telefon kameraları rektilineer çalışır, yani fotoğraf optik eksene göre yapılmış bir gnomonik izdüşümdür. Takımyıldızı fotoğrafın merkezinde değilse, şablonla fotoğraf arasındaki ilişki benzerlik dönüşümü değil homografidir. Optik eksen kaydıkça en iyi benzerlik uyumunun maksimum artık hatası (takımyıldızı çapına oranla) şöyle:

| Eksen kayması | 10° | 20° | 30° |
|---|---|---|---|
| En kötü takımyıldızı (Aslan) | %6,4 | %14,9 | %25,3 |
| Aralık (10 takımyıldızı) | %1,2–6,4 | %2,6–14,9 | %5,5–25,3 |

Spesifikasyondaki `r_frac = 0.04` ile bu durum, merkez dışındaki takımyıldızlarının çoğu zaman kaçırılması demek. Afin dönüşüm durumu pek düzeltmiyor. Homografi hatayı sıfırlıyor, ama 8 serbestlik derecesiyle 4–5 noktaya her zaman uyduğu için yanlış pozitif riski yüksek.

**Öneri:** Benzerlik dönüşümü (4 serbestlik derecesi) korunur, ama şablon optik eksene göre yeniden izdüşürülür:

1. **Ön doğrulama (bütün hipotezler, ucuz):** Hipotezden benzerlik dönüşümünü kur. Geniş yarıçapla (`r_frac_coarse`, yaklaşık 0.15) ön eşleşmeleri say.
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
| 30° | ≤ %25,3 | ≤ %6,1 | ≤ %0,90 |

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

- **Faz 2 sonrası — `01_eslestirme_saglamlik.ipynb`:** `invariant_tol`, `min_side_px`, `r_frac` ve `w1..w4` taraması; dönme, ölçek, eksik ve sahte yıldız ile eksen kaymasına karşı sağlamlık eğrileri; Kraliçe'nin yanlış pozitif oranı.
- **Faz 3 sonrası — `02_tespit_ayari.ipynb`:** MAD, Otsu ve adaptif eşik karşılaştırması, `k_mad` ve arka plan çekirdeği taraması, ara adım görselleri.
- **Faz 4 sonrası — `03_degerlendirme.ipynb`:** `results/*.csv` üzerinden karışıklık matrisi, rapor grafikleri ve hata örnekleri.
