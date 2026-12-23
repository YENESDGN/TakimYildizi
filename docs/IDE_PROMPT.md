# Takımyıldızı Tanıma Sistemi — IDE Geliştirme Talimatı

Bu doküman projenin hem görev tanımı hem de teknik spesifikasyonu. Baştan sona oku, sonra onay beklemeden **Faz 0**'dan başlayarak sırayla uygula.

---

## 0. Bağlam ve iş bölümü

**Proje:** Görüntü İşleme Tabanlı Takımyıldızı Tanıma Sistemi (Sayısal Görüntü İşleme dersi dönem projesi).

**Resmi açıklama:** Gece gökyüzü fotoğraflarındaki yıldızlar gürültü giderme, eşikleme ve bağlantılı bileşen analizi gibi klasik görüntü işleme yöntemleriyle tespit edilerek konum ve parlaklık bilgileri çıkarılacaktır. Tespit edilen yıldızların oluşturduğu geometrik desenler, ölçek ve dönmeden bağımsız üçgen tabanlı eşleştirme yöntemiyle, seçilmiş takımyıldızlarından oluşan yerel bir katalogla karşılaştırılacak ve ağırlıklı puanlama ile fotoğrafın hangi takımyıldızına ait olduğu belirlenecektir. Sonuç, takımyıldızı çizgileri fotoğraf üzerine çizilerek güven puanıyla birlikte web arayüzü üzerinden kullanıcıya sunulacaktır.

**İş bölümü:**
- **Sen (IDE tarafı):** `core` kütüphanesi, betikler, testler, API, web arayüzü.
- **Notebook tarafı ayrı yönetiliyor** (keşif, parametre ayarı, sağlamlık deneyleri, rapor grafikleri). `notebooks/` klasörüne dosya ekleme veya değiştirme; sadece içinde "bu klasör ayrı yönetiliyor" diyen bir `README.md` bırak.
- Notebook tarafı yalnızca şunları kullanacak, dolayısıyla bunlar senin **teslim sözleşmen**: public API (bölüm 4), `data/catalog.json`, `results/` altındaki CSV'ler ve `docs/HANDOFF.md`. Bunları güncel ve tutarlı tut.

---

## 1. İlkeler

- **Klasik görüntü işleme.** Derin öğrenme yok, model eğitimi yok.
- **Sadelik.** Veritabanı, kimlik doğrulama, iş kuyruğu, Docker, mikroservis yok. Gerekmeyen soyutlama katmanı yok.
- **Eşleştirmeyi kendin yaz.** astroalign, astrometry.net vb. pipeline'a bağımlılık olarak girmeyecek; projenin özü bu kısım.
- **Sihirli sabit yok.** Ayarlanabilir her değer `core/config.py` içindeki dataclass'larda varsayılanıyla durur; fonksiyonlar parametre nesnesini argüman olarak alır. (Notebook tarafı parametre taraması yapacak.) Parametre nesneleri `dict`'e çevrilebilir olsun.
- **Deterministik.** Rastgelelik içeren her fonksiyon `seed` ya da `np.random.Generator` alır.
- **Koordinatlar.** Dışarıya verilen tüm piksel koordinatları **orijinal görüntü çözünürlüğünde** olur (iç işlemde küçültme yapılsa bile).
- **Dil.** Tanımlayıcılar ve docstring'ler İngilizce; README, HANDOFF ve arayüz metinleri Türkçe.
- **Ortam.** Python ≥ 3.11, `venv` + `requirements.txt`. Proje `pip install -e .` ile kurulabilir olsun (notebook'lar `import core` yapacak). Bağımlılıklar: `opencv-python`, `numpy`, `scipy`, `pandas` (sadece katalog betiğinde), `fastapi`, `uvicorn`, `python-multipart`, `pytest`, `httpx` (TestClient için).

---

## 2. Proje yapısı

```
constellation-recognizer/
├── CLAUDE.md                 # kalıcı kurallar özeti (Faz 0'da oluştur)
├── README.md                 # Türkçe: kurulum, çalıştırma, demo
├── pyproject.toml
├── requirements.txt
├── core/
│   ├── __init__.py
│   ├── config.py             # tüm parametre dataclass'ları
│   ├── models.py             # veri sözleşmesi (dataclass'lar)
│   ├── catalog.py            # catalog.json yükleme, izdüşüm yardımcıları
│   ├── detection.py          # görüntü → yıldız listesi
│   ├── triangles.py          # üçgen üretimi, değişmezler, filtreler
│   ├── matching.py           # KD-tree sorgusu, hipotez, doğrulama
│   ├── scoring.py            # ağırlıklı puan, güven, "tanınamadı"
│   ├── render.py             # sonucu görüntüye çizme
│   ├── synthetic.py          # sentetik nokta kümesi ve görüntü üretimi
│   └── pipeline.py           # uçtan uca çağrı
├── scripts/
│   ├── download_data.py
│   ├── build_catalog.py
│   ├── make_synthetic.py
│   └── evaluate.py
├── api/
│   └── main.py               # FastAPI
├── web/                      # index.html, app.js, style.css (FastAPI servis eder)
├── data/
│   ├── raw/                  # indirilen ham dosyalar (gitignore) + MANIFEST.json
│   ├── catalog.json          # build_catalog çıktısı (git'e commit edilir)
│   ├── synthetic/            # make_synthetic çıktısı (gitignore, seed ile yeniden üretilir)
│   └── samples/real/         # kullanıcının ekleyeceği gerçek fotoğraflar + labels.csv
├── results/                  # evaluate çıktıları (CSV + params JSON, commit edilir)
├── notebooks/                # DOKUNMA — sadece README.md
├── docs/
│   ├── IDE_PROMPT.md         # bu doküman
│   └── HANDOFF.md            # notebook tarafı için devir notu (sürekli güncel)
└── tests/
```

`data/samples/real/labels.csv` şablonunu oluştur: `filename,true_abbr,source,notes` (`true_abbr` takımyıldızı yoksa `none`). Görselleri kullanıcı ekleyecek; sen internetten fotoğraf indirme.

---

## 3. Veri

### 3.1 İndirme — `scripts/download_data.py`

- **Yıldız kataloğu:** HYG v4.1 (~34 MB CSV, gerekli sütunlar: `hip`, `proper`, `mag`, `rarad`, `decrad`, `con`):
  `https://raw.githubusercontent.com/astronexus/HYG-Database/main/hyg/CURRENT/hygdata_v41.csv`
  (GitHub kopyası v4.1'de donduruldu; güncel sürümler `codeberg.org/astronexus/hyg` adresinde. Parlak yıldızlar için fark önemsiz, v4.1 kullan.)
- **Takımyıldızı çizgileri:** Stellarium `v0.22.2` Batı kültürü — eski, ayrıştırması kolay biçim: her satır `kısaltma segment_sayısı hip1 hip2 hip3 hip4 ...` (ardışık çiftler = çizgi segmentleri):
  `https://raw.githubusercontent.com/Stellarium/stellarium/v0.22.2/skycultures/western/constellationship.fab`
  Yedek: güncel `https://raw.githubusercontent.com/Stellarium/stellarium/master/skycultures/modern/index.json` (25.1+ JSON; `lines` alanı HIP **polyline** listeleridir, ardışık elemanlar segment oluşturur). Yedeği kullanırsan HANDOFF'a not düş.
- Ham dosyalar `data/raw/` altına; her dosyanın URL'si, indirme tarihi ve sha256'sı `data/raw/MANIFEST.json`'a yazılır.

### 3.2 Takımyıldızları

| Kısaltma | Türkçe | İngilizce | Grup |
|---|---|---|---|
| Ori | Avcı | Orion | MVP |
| UMa | Büyükayı | Ursa Major | MVP |
| Cas | Kraliçe | Cassiopeia | MVP |
| Cyg | Kuğu | Cygnus | MVP |
| Leo | Aslan | Leo | MVP |
| Sco | Akrep | Scorpius | genişletme |
| Gem | İkizler | Gemini | genişletme |
| Tau | Boğa | Taurus | genişletme |
| Per | Perseus | Perseus | genişletme |
| Boo | Çoban | Boötes | genişletme |

Onunu da katalog'a koy; eşleştirmede hangilerinin aktif olduğu `MatchParams.enabled_constellations` ile seçilsin (varsayılan: hepsi).

### 3.3 Katalog oluşturma — `scripts/build_catalog.py` → `data/catalog.json`

1. Çizgi dosyasındaki HIP numaralarını HYG ile `hip` üzerinden birleştir. **HYG'de `ra` saat cinsindendir**; karışıklığı önlemek için `rarad` / `decrad` sütunlarını kullan. Bulunamayan HIP olursa uyarı ver ve HANDOFF'a yaz.
2. **Merkez:** yıldızların birim vektörlerinin ortalaması → $(\alpha_0, \delta_0)$. RA'nın aritmetik ortalamasını alma (0h sarması).
3. **Gnomonik izdüşüm:**
   $$\cos c = \sin\delta_0\sin\delta + \cos\delta_0\cos\delta\cos(\alpha-\alpha_0)$$
   $$\xi = \frac{\cos\delta\,\sin(\alpha-\alpha_0)}{\cos c},\qquad \eta = \frac{\cos\delta_0\sin\delta-\sin\delta_0\cos\delta\cos(\alpha-\alpha_0)}{\cos c}$$
4. **Görüntü konvansiyonu:** $x = -\xi$, $y = -\eta$ (derece). Yani kuzey yukarı, doğu solda, y ekseni aşağı — fotoğrafla aynı el yönelimi. Bu dönüşüm **tek bir fonksiyonda** yapılır ve başka hiçbir yerde eksen çevrilmez.
5. Her yıldız için: `hip`, `name` (HYG `proper`, yoksa `null`), `mag`, `x`, `y`, `use_for_matching` (`mag <= match_mag_limit`, varsayılan 4.0).
6. Çizgiler: yıldız listesindeki indeks çiftleri. Sönük uç noktalar da listede kalır (çizimde lazım), sadece `use_for_matching=false` olur.
7. Üçgenler JSON'a yazılmaz; katalog yüklenirken hesaplanır.

`catalog.json` şeması:
```
{
  "version": 1,
  "built_at": "...",
  "sources": {...MANIFEST'ten...},
  "params": {"match_mag_limit": 4.0},
  "constellations": [
    {
      "abbr": "Ori", "name_tr": "Avcı", "name_en": "Orion",
      "center_ra_deg": ..., "center_dec_deg": ...,
      "stars": [{"hip": 27989, "name": "Betelgeuse", "mag": 0.45, "x": ..., "y": ..., "use_for_matching": true}, ...],
      "lines": [[0, 1], [1, 2], ...]
    }
  ]
}
```

---

## 4. Veri sözleşmesi (public API — notebook tarafı buna bağlı)

`core/models.py` (dataclass'lar):
- `Star`: `x, y` (float, orijinal px), `flux` (float, arka planı çıkarılmış yoğunluk toplamı), `area` (int), `peak` (float), `saturated` (bool).
- `DetectionResult`: `stars: list[Star]` (akıya göre azalan), `scale: float` (iç işlemdeki küçültme katsayısı), `debug: dict[str, np.ndarray] | None`.
- `MatchResult`: `status: "ok" | "unknown"`, `abbr: str | None`, `confidence: float`, `score: float`, `breakdown: dict` (`weighted_inliers`, `residual`, `brightness_corr`, `votes`), `transform: list[list[float]] | None` (2×3, şablon → görüntü), `matches: list[{template_idx, star_idx, residual_px}]`, `candidates: list[{abbr, score}]` (ilk 3), `n_detected: int`, `n_inliers: int`, `timing_ms: dict`.

Fonksiyonlar (imzaları değiştirirsen HANDOFF değişiklik günlüğüne yaz):
- `core.catalog.load_catalog(path) -> Catalog`
- `core.detection.detect_stars(image_bgr, params: DetectionParams, debug: bool = False) -> DetectionResult`
- `core.matching.recognize(stars, catalog, params: MatchParams) -> MatchResult`
- `core.pipeline.run(image_bgr, catalog, params: PipelineParams, debug: bool = False) -> (DetectionResult, MatchResult)`
- `core.render.render_result(image_bgr, match, catalog, params: RenderParams) -> np.ndarray`
- `core.synthetic.make_point_set(...)`, `core.synthetic.render_star_field(...)` (bölüm 6)

`detect_stars(debug=True)` şu ara görüntüleri döndürür: `gray`, `background`, `subtracted`, `denoised`, `mask`, `components_overlay`. Arayüzdeki "ara adımlar" sekmesi ve notebook'lar bunları kullanacak.

---

## 5. Algoritma

### 5.1 Yıldız tespiti (`DetectionParams` varsayılanları parantez içinde)
1. Griye çevir; uzun kenar `max_side`'dan (1600) büyükse küçült, katsayıyı sakla.
2. **Arka plan çıkarma:** büyük çekirdekli median (`bg_ksize` 51) ile arka plan tahmini, çıkar. Not: büyük çekirdekli `medianBlur` yalnızca 8-bit görüntüde çalışır.
3. **Gürültü giderme:** Gauss (`denoise_sigma` 1.0).
4. **Eşik:** `median + k · 1.4826 · MAD` (`k_mad` 4.0). Eşik yöntemi parametreyle seçilebilir olsun: `"mad"` (varsayılan), `"otsu"`, `"adaptive"` — notebook tarafı karşılaştıracak.
5. **Bağlantılı bileşenler** (8-komşuluk, `connectedComponentsWithStats`).
6. **Filtre:** alan `min_area` (2) ile `max_area_frac · görüntü alanı` (0.002) arası; ikinci momentlerden hesaplanan uzama ≤ `max_elongation` (3.0) — uçak/uydu izlerini eler.
7. **Parlaklık:** `connectedComponentsWithStats` merkezi yoğunluk ağırlıklı değildir. Her bileşen için arka planı çıkarılmış yoğunluk toplamını (akı) ve **yoğunluk ağırlıklı merkezi** kendin hesapla. `peak >= saturation_level` (250) ise `saturated=True`.
8. Akıya göre sırala (eşitlikte alan), en parlak `top_n` (25) yıldızı tut, koordinatları orijinal çözünürlüğe ölçekle.

### 5.2 Üçgen değişmezleri (`core/triangles.py`)
- Kenarlar $L_1 \le L_2 \le L_3$; değişmez $\mathbf{f} = (L_1/L_3,\ L_2/L_3)$. Köşe sırası kenar sırasına göre kanonik.
- **Yönelim:** görüntü konvansiyonunda kanonik köşe sırasıyla çapraz çarpımın işareti saklanır; eşleşmede işaretler aynı olmalı (yansımaları erkenden eler).
- **Dejenere filtre:** en küçük iç açı < `min_angle_deg` (10°) ise at — Avcı'nın kemeri gibi neredeyse doğrusal üçlüler.
- **Belirsiz sıralama:** $(L_2-L_1)/L_3$ veya $(L_3-L_2)/L_3$ < `ambiguity_tol` (0.02) ise atma; olası köşe eşlemelerinin hepsini hipotez olarak üret, doğrulama eler.
- Görüntü: `top_n` yıldızın tüm üçlüleri. Katalog: her takımyıldızının `use_for_matching` yıldızlarının tüm üçlüleri.

### 5.3 Hipotez ve doğrulama (`core/matching.py`, `MatchParams`)
1. Katalog değişmezleri tek bir `scipy.spatial.KDTree`'de; görüntü üçgenleri `invariant_tol` (0.015) yarıçapıyla sorgulanır.
2. Her eşleşme bir hipotez: (takımyıldızı, 3 köşe eşlemesi). Takımyıldızı başına en iyi `max_hypotheses` (300) hipotez (değişmez mesafesine göre).
3. Her hipotez için `cv2.estimateAffinePartial2D` ile benzerlik dönüşümü (dönme + tek ölçek + öteleme; yansıma içeremez).
4. Şablonun `use_for_matching` yıldızlarını görüntüye yansıt; her biri için yarıçap $r$ içindeki en yakın tespit edilmiş yıldız → eşleşme (bire bir, mesafeye göre açgözlü).
   $r = \max(\text{r\_min\_px}=3,\ \text{r\_frac}=0.04 \times \text{yansıtılmış şablonun çapı})$
5. Tüm eşleşmelerle dönüşümü bir kez yeniden kestir, eşleşmeleri yeniden say.
6. Takımyıldızı başına en iyi hipotezi tut.

### 5.4 Ağırlıklı puan, güven ve "tanınamadı" (`core/scoring.py`, `ScoreParams`)
$$S = w_1\,\frac{\sum_{i\in\text{eşleşen}} p_i}{\sum_i p_i} + w_2\left(1-\frac{\bar e}{r}\right) + w_3\,\max(0,\rho) + w_4\,\hat v$$
- $p_i = 10^{-0.4\,m_i}$ (şablon yıldızının parlaklık ağırlığı; toplamlar `use_for_matching` yıldızları üzerinden)
- $\bar e$: eşleşmelerin ortalama artık hatası (px)
- $\rho$: eşleşen yıldızlarda görüntü akısı ile $-m$ arasındaki Spearman sıra korelasyonu (eşleşme < 3 ise 0)
- $\hat v$: takımyıldızının üçgen oyu / en yüksek oy
- Ağırlıklar varsayılan `(0.4, 0.2, 0.2, 0.2)`.
- **Güven:** $\text{conf} = S_1 \cdot \min\left(1, \frac{S_1 - S_2}{m}\right)$, `margin_scale` $m = 0.2$ ($S_2$ yoksa 0).
- **Tanınamadı:** `n_inliers < min_inliers` (4) veya $S_1 <$ `min_score` (0.5) ise `status="unknown"`, `abbr=None`; adaylar yine döndürülür.

### 5.5 Çizim (`core/render.py`, `RenderParams`)
Aynı dönüşümle **tüm** çizgi uç noktalarını (sönükler dahil) yansıt ve çiz; eşleşen yıldızlara halka; köşeye Türkçe ad + güven yüzdesi. Yıldız adı etiketleri isteğe bağlı. Renkler ve kalınlıklar parametre.

---

## 6. Sentetik veri (`core/synthetic.py`, `scripts/make_synthetic.py`)

- `make_point_set(template, rng, rotation_deg=None, scale_px=None, noise_px=0.5, drop_frac=0.2, extra_frac=0.3, image_size=(1600, 1067))` → `(stars, truth)`. `None` olan dönüşüm parametreleri rastgele seçilir. Sahte noktalar gezegen/uçak taklidi; akılar parlaklıkla tutarlı ($\propto 10^{-0.4 m}$) ama gürültülü. `truth`: doğru `abbr`, dönüşüm, hangi noktanın gerçek/sahte olduğu.
- `render_star_field(stars, image_size, rng, psf_sigma=(1.0, 2.0), bg_gradient=..., noise_sigma=..., hot_pixels=..., saturation=True)` → 8-bit BGR görüntü.
- Takımyıldızı içermeyen "boş alan" örnekleri de üretilebilsin (rastgele noktalar) — tanınamadı oranını ölçmek için.
- `scripts/make_synthetic.py --n-per-class --seed` → `data/synthetic/` + `labels.csv` (+ her görüntünün truth JSON'u).

---

## 7. API ve web arayüzü

**API (`api/main.py`):**
- `POST /api/recognize` — multipart görsel (jpg/png, ≤ 15 MB), `debug` bayrağı. Yanıt: `MatchResult` alanları + `stars` + `lines_px` (`[[x1,y1,x2,y2], ...]`) + `annotated_image` (base64) + `debug_images` (sadece `debug=true` ise, base64) + `timing_ms`.
- `GET /api/constellations` — aktif takımyıldızı listesi (abbr, Türkçe/İngilizce ad, yıldız sayısı).
- `GET /api/health`.
- Katalog uygulama açılışında bir kez yüklenir. Hatalı/bozuk görsele anlamlı 4xx döner.
- Sonuç görselinin doğru yönde görünmesi için EXIF yönelimini uygula (algoritma dönmeden bağımsız olduğu için tanımayı etkilemez, sadece gösterimi).

**Web (`web/`, FastAPI static olarak servis eder, framework yok, Türkçe):**
- Sürükle-bırak yükleme, yükleniyor durumu.
- Sonuç: çizilmiş görsel, orijinal ↔ sonuç geçişi, takımyıldızı adı, güven çubuğu, puan dökümü, ilk 3 aday; "tanınamadı" durumu için ayrı ve anlaşılır bir görünüm.
- **"Ara adımlar" sekmesi:** debug görüntülerini sıralı ızgarada başlıklarıyla göster. Görüntü işleme dersi için arayüzün en önemli parçası bu.
- İsteğe bağlı (vakit kalırsa): "gelişmiş" panelde `k_mad` kaydırıcısı.

---

## 8. Değerlendirme betiği — `scripts/evaluate.py`

- `--set synthetic|real|all --seed --out results/`.
- Görüntü başına bir satır: `image, set, true_abbr, pred_abbr, status, confidence, score, weighted_inliers, residual, brightness_corr, votes, n_detected, n_inliers, runtime_ms` + sentetikse üretim parametreleri (rotation, scale, noise_px, drop_frac, extra_frac) + tespit için precision/recall ve ortalama konum hatası (sentetik truth'tan).
- Çalıştırmanın tüm parametreleri yanına `*_params.json` olarak yazılır.
- Konsola özet: top-1, top-3, tanınamadı doğruluğu, ortalama süre.
- **Grafik çizme** — o kısım notebook tarafında.

---

## 9. Testler (`pytest`)

- **El yönelimi (en önemli test):** Avcı şablonunda Betelgeuse (HIP 27989) sol üstte, Bellatrix (HIP 25336) sağ üstte, Rigel (HIP 24436) sağ altta olmalı. Görüntü konvansiyonunda (y aşağı) $(\text{Bel}-\text{Bet}) \times (\text{Rig}-\text{Bet}) > 0$. Bu test kırmızıysa projeksiyon aynalıdır.
- İzdüşüm: merkez (0, 0)'a düşer; HYG `rarad/decrad` birimleri doğru.
- Değişmezler: rastgele üçgen döndürme/ölçek/ötelemede sabit; yansımada değişmez aynı, yönelim işareti ters.
- Dejenere filtre doğrusal üçlüyü eler; belirsiz sıralamada birden fazla eşleme üretilir.
- Eşleştirici (nokta kümesi düzeyinde, sabit seed): aktif her takımyıldızı için rastgele dönüşüm, %20 eksik, %30 sahte noktayla top-1 doğruluk ölçülür ve raporlanır; hedef ≥ %90.
- Boş alan: rastgele nokta kümelerinde çoğunlukla `unknown`.
- Tespit: sentetik görüntüde parlak yıldızlarda recall ≥ 0.9, ortalama konum hatası < 1 px.
- API: TestClient ile sentetik bir görselle uçtan uca çağrı; şema alanları mevcut.

Hedefler tutmazsa sayıları uydurma ya da testi gevşetme; gerçek değeri ve olası nedeni HANDOFF'a yaz.

---

## 10. Fazlar ve çalışma şekli

| Faz | İş | Çıkış kriteri |
|---|---|---|
| 0 | Repo, `.gitignore`, `pyproject`, `requirements`, `CLAUDE.md`, `notebooks/README.md`, `labels.csv` şablonu, `download_data.py` | İndirme çalışıyor, MANIFEST dolu |
| 1 | `build_catalog.py`, `catalog.py`, `config.py`, `models.py` | `catalog.json` üretildi; el yönelimi testi yeşil |
| 2 | `triangles.py`, `matching.py`, `scoring.py`, `synthetic.make_point_set` | Nokta kümesi düzeyinde eşleştirici testleri çalışıyor, doğruluk raporlandı |
| 3 | `detection.py`, `synthetic.render_star_field`, `make_synthetic.py` | Tespit testleri çalışıyor; debug görüntüleri üretiliyor |
| 4 | `pipeline.py`, `render.py`, `evaluate.py` | Sentetik sette uçtan uca değerlendirme CSV'si `results/` altında |
| 5 | `api/main.py` | API testleri yeşil |
| 6 | `web/` | Yerelde demo yapılabiliyor; README'de çalıştırma adımları |

Eşleştirici tespitten önce geliyor, çünkü sadece katalog verisiyle test edilebiliyor.

**Çalışma şekli:**
- Fazları sırayla tamamla. Her fazın sonunda: `pytest` çalıştır → `docs/HANDOFF.md`'yi güncelle → `feat(faz-N): ...` biçiminde commit at. **Push yapma**; push'u kullanıcı yapacak.
- Bir çıkış kriteri makul bir uğraşa rağmen tutmazsa: durumu HANDOFF'a yaz; sonraki faz buna bağlı değilse devam et, bağlıysa dur ve kısa bir raporla kullanıcıya sor.
- Bu spesifikasyondan sapman gereken bir tasarım kararı çıkarsa (veri biçimi, public API, algoritma adımı) kendi başına değiştirme; gerekçesiyle kullanıcıya sor.
- Faz 0'da `CLAUDE.md` oluştur: bölüm 1 (ilkeler), bölüm 4 (sözleşme), `notebooks/` kuralı ve bölüm 11'deki tuzakların kısa özeti; tam spesifikasyon için `docs/IDE_PROMPT.md`'ye referans ver. Bu dokümanı da `docs/IDE_PROMPT.md` olarak repoya koy.
- Tüm fazlar bitince kullanıcıya: neyin bittiği, test sonuçları, sentetik değerlendirme özeti ve çalıştırma komutlarını içeren kısa bir özet ver.

---

## 11. `docs/HANDOFF.md` (notebook tarafının tek bilgi kaynağı)

Her faz sonunda güncel tut:
1. **Durum:** faz tablosu (bitti / kısmen / açık) ve tarih.
2. **Kurulum ve çalıştırma:** komutlar.
3. **Public API:** gerçek imzalar, dönüş tipleri.
4. **Parametreler:** her dataclass alanı için ad, varsayılan, anlam, **önerilen tarama aralığı**.
5. **Veri dosyaları:** yollar ve şemalar (`catalog.json`, `labels.csv`, `results/*.csv`).
6. **Son değerlendirme özeti:** hangi CSV, temel sayılar.
7. **Bilinen sorunlar ve açık sorular:** notebook tarafında incelenmesi gerekenler (ör. "Cas, Per ile karışıyor", "k_mad 3–5 arası taranmalı").
8. **Değişiklik günlüğü:** public API veya veri şeması değişiklikleri.

---

## 12. Bilinen tuzaklar

- **Ayna görüntüsü:** eksen çevirme yalnızca izdüşüm fonksiyonunda (bölüm 3.3/4). El yönelimi testi bunu yakalar.
- **Birim:** HYG `ra` saat cinsinden → `rarad/decrad` kullan.
- **RA sarması:** merkez hesabında RA ortalaması alma; birim vektör ortalaması kullan.
- **Doğrusal üçlüler:** kenar oranı filtresi yetmez (1:1:2 oranında doğrusal üçlü), iç açı filtresi şart.
- **Koordinat ölçeği:** iç küçültmeden sonra dışarıya orijinal çözünürlükte koordinat ver.
- **Doyum:** satüre parlak yıldızlarda akı sıralaması bozulur; eşitlikte alan.
- **Katalog dışı cisimler:** gezegen, uçak, uydu → sahte yıldız; eşleştirici aykırı noktalara dayanıklı olmalı.
- **`medianBlur`:** büyük çekirdek yalnızca 8-bit görüntüde.

---

## 13. Onaylanmış spesifikasyon değişiklikleri

Kaynak: [`notebooks/FINDINGS.md`](../notebooks/FINDINGS.md). Kullanıcı onayı: 2026-12-21. Bu bölüm önceki bölümlerle çelişirse bu bölüm geçerlidir.

### 13.1 Yeniden merkezleme ile doğrulama (FINDINGS öneri 1)
Telefon fotoğrafı optik eksene göre gnomonik izdüşümdür; takımyıldızı merkez dışındaysa şablon–görüntü ilişkisi benzerlik değil homografidir. Benzerlik dönüşümü (4 SD) korunur, şablon optik eksene göre yeniden izdüşürülür:
1. **Ön doğrulama** (tüm hipotezler): benzerlik dönüşümü + geniş yarıçap `r_frac_coarse` (0.15) ile ön eşleşme sayımı.
2. **Yeniden merkezleme** (takımyıldızı başına en iyi `recenter_top_k` (3) hipotez): görüntü merkezini ters dönüşümle şablon düzlemine taşı → ters gnomonik ile $(\alpha_c, \delta_c)$ → şablonu bu noktaya göre yeniden izdüşür → benzerliği yeniden kestir; `recenter_iters` (2) kez.
3. **Son doğrulama:** dar yarıçap `r_frac` (0.04) ile eşleşme ve puan (bölüm 5.3 adım 4–6, 5.4).

Gerekenler:
- `catalog.json`: her yıldıza `ra_deg`, `dec_deg`.
- `core/catalog.py`: ters gnomonik izdüşüm (ileri izdüşümle aynı konvansiyon).
- `MatchParams`: `r_frac_coarse`, `recenter_top_k`, `recenter_iters`.
- `MatchResult`: `tangent_ra_deg`, `tangent_dec_deg` (dönüşümün uygulandığı şablonun izdüşüm merkezi). `transform`, bu noktaya göre izdüşürülmüş şablondan görüntüye dönüşümdür; `render.py` çizgileri aynı izdüşümle çizer.
- Varsayım: görüntü merkezi = optik eksen (kırpılmış görsellerde düzeltme kısmidir).

### 13.2 `min_side_px` filtresi (FINDINGS öneri 2)
Görüntü üçgenlerinde en kısa kenar, çalışma çözünürlüğünde `min_side_px`'ten (30; tarama 0–60) kısaysa üçgen atılır. Yalnızca görüntü tarafına uygulanır, katalog üçgenlerine uygulanmaz.

### 13.3 `recognize` imzası (kullanıcı onayı: 2026-12-21)
`core.matching.recognize(stars, catalog, params: MatchParams, *, image_size=None, scale=1.0) -> MatchResult`
- `image_size` (genişlik, yükseklik; orijinal px): görüntü merkezi = optik eksen (§13.1). `None` ise yeniden merkezleme atlanır.
- `scale`: `DetectionResult.scale`; `min_side_px` (§13.2) orijinal px'te `min_side_px / scale` olarak uygulanır. `pipeline.run` her ikisini de geçirir.

### 13.4 Sentetik nokta kümesi: fiziksel kamera modeli (kullanıcı onayı: 2026-12-21)
`make_point_set` yıldızları optik eksen T'ye göre gnomonik izdüşürür; T görüntü merkezine düşer, takımyıldızının karedeki yeri T ile merkez arasındaki açıdan gelir (`offset_deg` anahtar kelime argümanı; `None` = rastgele kare içi konum). Böylece "görüntü merkezi = optik eksen" varsayımıyla tutarlıdır ve eksen dışı bozulma gerçekçidir.

### 13.5 `invariant_tol` varsayılanı (kullanıcı onayı: 2026-12-21)
0.015 → 0.02 (FINDINGS).

### 13.6 Puan formülü ve varsayılanlar — FINDINGS varyant A (kullanıcı onayı: 2026-12-22)
- 1. terim: $\sum_{eşleşen} p_i / \sum p_i$ yerine $n/M$ (eşleşen / `use_for_matching` şablon yıldızı). `breakdown["weighted_inliers"]` anahtarı korunur, değeri $n/M$'dir; parlaklık ağırlıklı oran `breakdown["brightness_weighted_inliers"]` olarak raporlanır.
- Varsayılanlar: `w_inliers, w_residual, w_brightness, w_votes = 0.4, 0.5, 0.1, 0.0`; `min_score = 0.77`; `r_frac_coarse = 0.08`.
- Oylar hipotez üretiminde sayılmaya devam eder; `w_votes = 0` ile puana girmez.

### 13.7 Sentetik üreteçte `drop_mode` (kullanıcı onayı: 2026-12-22)
`make_point_set` (ve görüntü üreteci) `drop_mode="random" | "faintest"` anahtar kelime argümanı alır; varsayılan `"random"` (mevcut davranış). `"faintest"` en sönük yıldızlardan başlayarak düşürür.

### 13.8 En az 5 eşleşme ve kadir sınırlı eksiltme — FINDINGS karar A (kullanıcı onayı: 2026-12-22)
- `ScoreParams.min_inliers`: 4 → 5.
- `make_point_set`: `drop_mode="maglimit"` ve `mag_limit_range=(3.5, 4.5)`. Her çağrıda bir sınır kadir $L$ çekilir, $m > L$ olan şablon yıldızları düşer, `drop_frac` yok sayılır; `truth["mag_limit"]` $L$ değerini taşır. Fonksiyonun varsayılanı `"random"` kalır.
- `make_synthetic.py` ve `evaluate.py`: `--drop-mode` varsayılanı `maglimit`. `evaluate.py`, hazır seti yalnızca aynı senaryoyla üretilmişse yeniden kullanır.

### 13.9 Tespitte iki ek adım (kullanıcı onayı: 2026-12-23)
- **Sıcak piksel ayıklama:** `hot_pixel_median_ksize = 3`. Gri görüntüye, küçültmeden **önce**, orijinal çözünürlükte median filtre; 0 = kapalı.
- **Gürültü alt sınırı:** `min_noise_sigma = 0.3` gri seviye. MAD eşiği $\text{med} + k\cdot\max(1{,}4826\cdot\text{MAD},\ \sigma_{min})$ olur. 0,3, 8 bitlik yuvarlama hatasının standart sapmasıdır ($1/\sqrt{12}\approx 0{,}29$).
- İkisi birlikte kullanılmalı: median tek başına gürültüyü sıfıra yaklaştırıp eşiği çökertiyor.

### 13.10 Varsayılanlar (kullanıcı onayı: 2026-12-23)
`top_n` 25 → 40, `recenter_top_k` 3 → 20, `k_mad` 4 → 5.

### 13.11 Aday sıralaması, küçük şablon eşiği ve güven farkı (2026-12-23; "projeyi bitir" yetkisiyle notebook tarafı uyguladı)
Gerçek fotoğraflarda bulundu. Kraliçe'nin 5 yıldızlı şablonu, 3–4 yıldızla $S = 0{,}89$'a kadar çıkabiliyor. Böyle bir aday kabul edilemez, ama §5.4'ün harfiyen uygulanmasında birinci sırada kaldığı için doğru takımyıldızını engelliyor (Akrep: "tanınamadı") ya da güveni düşürüyordu.
- **Sıralama** (`rank_eligible_first = True`): önce kabul koşullarını sağlayanlar, sonra en az `min_inliers` eşleşmesi olanlar, sonra $S$.
- **Küçük şablon eşiği:** en fazla `small_template = 5` yıldızlı şablonlarda `min_score` yerine `min_score_small = 0.88`. Yalnızca Kraliçe'yi etkiler. Beş yıldız eşleşince 1. terim zaten tam puan olduğundan rastlantılar 0,876'ya kadar çıkıyor; gerçek eşleşmelerin medyanı 0,985.
- **Güven:** $S_2$, `min_inliers` koşulunu sağlayan rakiplerin en iyisidir ve her rakip kendi eşiğine göre ölçülür: $S_2 = \max_j (S_j - \tau_j + \tau_1)$, $\tau$: o şablonun eşiği.
- `MatchResult.candidates` girdilerine `n_inliers` ve `min_score` eklendi. `rank_eligible_first = False` eski davranışı verir.
