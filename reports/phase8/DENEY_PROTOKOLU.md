# Aşama 8: DistilBERT karşılaştırması, deney protokolü (taslak, onay bekliyor)

Tarih: 5 Aralık 2026. Bu belge eğitimden **önce** yazıldı. Pilot bittikten sonra son hâli `ON_KAYIT.md` olarak
depoya işlenir (8.2). O andan sonra protokol değişmez; test sonucu ne çıkarsa çıksın raporlanır.

Değişmeyenler: resmî temel model `fc-371af285-53b0a596` (TF-IDF + LR, isotonic, eşik 0,83), backend, frontend,
Aşama 1–5 raporları ve v2 veri sürümü. Aşama 8 kodu yalnızca `scripts/phase8/` altında durur ve temel sistemi
yalnızca okur. DistilBERT ürüne bağlanmaz. Bu, çevrimdışı bir karşılaştırma deneyidir.

## 1. Soru

Aynı veri, aynı zaman ayrımı ve **aynı hata hedefi** (otomatik yönlendirilen kayıtlarda ürün hatası ≤ %5,
aynı istatistiksel eşik yöntemi) altında DistilBERT, TF-IDF + LR'ye göre daha fazla kaydı güvenle otomatik
yönlendirebiliyor mu (kapsam), ve bunun maliyeti ne?

## 2. Veri ve bölmeler: hangi kayıt hangi amaçla

Kaynak dosyalar DATA.md'deki SHA256 ile birebir: `subset_v2.parquet` (`19ecbf9d…`), `val2021_full.parquet` (`f9028a7e…`).
Bölmeler `scripts/phase8/make_splits.py` ile üretildi (seed 42, deterministik; iki kez çalıştırıldı, aynı çıktı).
Kimlik listesi: `data/phase8/splits.parquet`, içerik SHA256 `45a91c0a…b75d` ([splits_manifest.json](splits_manifest.json)).

| Bölme | Yıl | Kayıt | Kaynak | Tek kullanım amacı |
|---|---|---|---|---|
| TRAIN | 2017–2020 | 43.893 | subset_v2 | DistilBERT ağırlıklarının güncellenmesi |
| D_ES | 2021 | 10.000 | val2021_full, K dışı | Epoch sonu ölçüm ve erken durdurma (en iyi checkpoint) |
| D_HP | 2021 | 10.000 | val2021_full, K ve D_ES dışı | Hiperparametre yapılandırması seçimi |
| K | 2021 | 10.964 | subset_v2'nin 2021 kısmı | Isotonic kalibrasyon ve temkinli eşik seçimi |
| TEST | 2022–2025 | 43.934 | subset_v2 | Ön kayıttan sonra, seçilen tek model için bir kez ölçüm |

- TRAIN, K ve TEST, temel modelin kullandığı kümelerle birebir aynı (sayılar ve kimlikler).
- K, temel modelin 0,83 eşiğini seçtiği küme. DistilBERT'in eşiği de aynı kümede, aynı yöntemle seçilir.
  Böylece iki model aynı veri üzerinde, aynı kuralla eşik alır.
- D_ES ve D_HP ürün katmanlı seçildi (sınıf oranları 2021 ile aynı). Birbirinden ayrı tutuldu: erken durdurmanın
  seçtiği checkpoint'in skoru iyimser olur, yapılandırmalar bu yüzden başka bir kümede (D_HP) karşılaştırılır.
- TEST kodda kilitli: `common.load_splits` TEST'i yalnızca `ON_KAYIT.md` depodayken ve son değerlendirme betiği
  açıkça isterse yükler. Pilot ve ızgara betikleri K'yı ve TEST'i hiç yüklemez.

## 3. Sızıntı denetimi (eğitimden önce yapıldı)

Her bölme çifti için dört ölçüt: Complaint ID, ham metnin SHA256'sı, temiz metnin SHA256'sı, yalnız harf/rakam
bırakılmış metnin SHA256'sı.

| Denetim | Sonuç |
|---|---|
| Kaynak dosyaların SHA256'ları DATA.md ile aynı | ✅ |
| TRAIN / K / TEST sayıları temel modelle aynı (43.893 / 10.964 / 43.934) | ✅ |
| Zaman: TRAIN ≤ 2020, D_ES / D_HP / K yalnız 2021, TEST ≥ 2022 | ✅ |
| D_ES ve D_HP: dört ölçütte de hiçbir bölmeyle çakışma yok | ✅ |
| TRAIN / K / TEST arasında kimlik, ham metin ve temiz metin çakışması yok | ✅ |
| Bölme içinde tekrar kimlik yok; bütün etiketler eğitimde var | ✅ |
| val2021_full'daki `text` sütunu, temel modelin temizleme fonksiyonuyla aynı | ✅ |

Bulunan ve düzeltilen: val2021_full temiz metne göre tekilleştirilmişti. Yalnız noktalama/boşluk farkı olan
kopyalar D havuzunda kalıyordu (ilk denemede D_ES–K 33, D_HP–K 21, D_ES–D_HP 25 kayıt). D havuzundan TRAIN, K
ve TEST'teki bir metnin harf/rakam kopyası olan 457 kayıt çıkarıldı; D_HP de D_ES'in kopyalarını dışlayarak seçildi.
Sonuçta D bölmelerinde çakışma 0.

Devralınan, değiştirilmeyen: temel modelin kendi kümeleri arasında 8 harf/rakam kopyası var
(TRAIN–K 4, TRAIN–TEST 1, K–TEST 3). Bunlar Aşama 1'den beri aynı. Kümeleri değiştirmek temel sonuçları
bozacağı için dokunulmadı. Etkisi testte duyarlılık analiziyle raporlanır (bölüm 6).

Bilgi amaçlı (sızıntı sayılmaz): metnin ilk 200 harf/rakamı aynı olan, ama devamı farklı kayıtlar var
(ör. TRAIN–TEST 21, D_ES–K 201). Bunlar CFPB'de yaygın şablon mektuplar (farklı kişiler, farklı şikâyetler).
İki modeli aynı ölçüde etkiler. Testte duyarlılık analizinde ayrıca çıkarılarak da raporlanır.

Model kaynağı: `distilbert-base-uncased` BookCorpus ve İngilizce Wikipedia'yla (2019) önceden eğitildi. CFPB
şikâyetleri bu kaynaklarda yok. Kullanılan Hugging Face commit kimliği ön kayda yazılır.

## 4. Model ve eğitim (sabit ayarlar)

| Ayar | Değer |
|---|---|
| Model | `distilbert-base-uncased` (66 M parametre), 9 sınıflı sınıflandırma başı |
| Girdi | Temel modelle aynı temiz metin (`clean_text`: XXXX maskeleri ve tutar kalıbı temizlenmiş, küçük harf) |
| Kayıp | Sınıf ağırlıklı çapraz entropi, ağırlıklar scikit-learn `balanced` formülüyle (LR'deki `class_weight='balanced'` ile aynı ilke) |
| Optimizasyon | AdamW, weight decay 0,01, %6 ısınma + doğrusal azalma, gradyan kırpma 1,0, fp32 |
| Etkin batch | 32 (örn. 16 × 2 birikim; pilot bellek sonucuna göre 8 × 4 olabilir, etkin batch değişmez) |
| Epoch | en fazla 4; her epoch sonunda D_ES; macro-F1 1 epoch iyileşmezse durur; en iyi checkpoint tutulur |
| Seed | 42 (tek tohum; MPS işlemleri bit düzeyinde deterministik değildir, bu sınırlılık olarak yazılır) |
| Kod | sade PyTorch döngüsü (`scripts/phase8/bert.py`); Trainer/accelerate yok |

Hiperparametre ızgarası (6 yapılandırma, önceden sabit): öğrenme oranı {2e-5, 3e-5, 5e-5} × max_len {256, 512}.
Seçim: D_HP macro-F1 en yüksek olan; eşitlikte (±0,001) D_HP log-loss düşük olan, yine eşitse daha kısa max_len.
Pilotta önceden yazılmış tek istisna: max_len 512 bellek yetmezliği verirse ya da yapılandırma başına tahmini süre
8 saati aşarsa ızgara max_len 256 ile 3 yapılandırmaya iner. Bu karar yalnızca bellek/süre ölçümüne dayanır.

## 5. Kalibrasyon ve eşik (temel modelle aynı yöntem)

1. Seçilen modelin K üzerindeki softmax olasılıkları alınır (model K ile hiç eğitilmez ve ayarlanmaz).
2. Kalibrasyon yöntemi sabit: isotonic (temel modelle aynı scikit-learn bire-karşı-diğerleri isotonic + normalizasyon).
   Yeni bir yöntem seçimi yapılmaz.
3. Eşik: K içinde 5 katlı katmanlı OOF isotonic olasılıklar (StratifiedKFold, seed 42). `fincomplaint.metrics.threshold_ucb`
   aynı argümanlarla: hedef ürün hatası %5, α 0,05, ızgara 0,99 → 0,01 (99 eşik), Clopper-Pearson üst sınırı +
   Bonferroni. Sonuç DistilBERT'in kendi eşiği τ_B'dir. 0,83'e sabitlenmez.
4. Son kalibratör K'nın tamamıyla bir kez yeniden kurulur (temel modelle aynı).

## 6. Test ölçümü (bir kez) ve karşılaştırma

Temel model için resmî modelden kayıt bazında tahminler yeniden hesaplanır. Aynı sayıları verdiği
1e-12 toleransla doğrulandı (`verify_model_release.py`). Böylece eşli testler yapılabilir.

Birincil: eşit hata hedefinde **kapsam** (otomatik yönlendirilen pay): LR @ 0,83 ve DistilBERT @ τ_B. Yanında gerçekleşen
otomatik kısım hatası ve %5 hedefinin testte tutup tutmadığı.

İkincil: accuracy, macro-F1, sınıf bazında F1, ECE (15 kutu, temel raporlarla aynı), Brier, yıllara göre (2022–2025)
kapsam ve hata; maliyet (eğitim süresi, M2'de kayıt başına çıkarım süresi, model boyutu, bellek).

İstatistik: eşli bootstrap (2.000 tekrar, seed 42) ile Δkapsam, Δaccuracy ve Δmacro-F1 için %95 aralık; McNemar
testi (top-1 doğruluk). Duyarlılık: devralınan 4 harf/rakam kopyası ve 21 şablon benzeri test kaydı çıkarılarak tekrar.

Kurallar: test sonucu görüldükten sonra hiçbir ayar, eşik, yöntem ya da veri değiştirilmez. Ek analiz yapılırsa
"ön kayıt dışı" diye ayrı başlıkta raporlanır. DistilBERT daha kötü çıkarsa da sonuç aynen raporlanır.

## 7. Kapsam dışı

- Sorun (issue) Top-3 aşaması (8B): bu karşılaştırmada yok. Temel sistemin sorun modelleri aynen kalır.
- DistilBERT'in backend'e bağlanması: ayrı karar, ayrı aşama.

## 8. Adımlar ve onay kapıları

| Adım | İçerik | Kim / nerede | Onay |
|---|---|---|---|
| 8.0 | Ortam ve uyumluluk denetimi (`check_env.py`) | Mac M2 | |
| 8.1 | Pilot (`pilot.py`): 2.000 TRAIN + 1.000 D_ES, 1 epoch, max_len 256 ve 512 | Mac M2 | |
| 8.2 | Pilot raporu + `ON_KAYIT.md` (commit kimliği, paket sürümleri, batch kararı) | depo | **Sena onayı → tam eğitim** |
| 8.3 | 6 (ya da 3) yapılandırmalı tam eğitim, D_ES erken durdurma, D_HP seçim | Mac M2 | |
| 8.4 | K'da kalibrasyon ve τ_B | Mac M2 | |
| 8.5 | Test bir kez, karşılaştırma raporu | Mac M2 → depo | Sena incelemesi |
