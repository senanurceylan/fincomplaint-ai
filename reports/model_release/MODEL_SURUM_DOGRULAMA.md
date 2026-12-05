# Model sürümü fc-371af285-53b0a596: doğrulama ve uçtan uca test

Tarih: 5 Aralık 2026. Kod: `main` @ `f54adf1`. Bu belge yeni bir model sürümünü doğrular. Aşama 1–5 deney raporları,
veri bölmeleri, 0,83 eşiği, isotonic kalibrasyon ve insan denetimli karar politikası **değiştirilmedi**.

## 1. Neden yeni bir sürüm?

Aşama 5'te kullanılan model dosyaları (`fc-a26a9e6e-c6d134af`) yalnızca kapanan bir bulut ortamında duruyordu (model
dosyaları GitHub'a gitmez). Modeller 28 Kasım 2026'da depodaki betiklerle, aynı veri ve aynı ayarlarla yeniden üretildi.

| | Önceki | Yeni |
|---|---|---|
| Model sürümü | `fc-a26a9e6e-c6d134af` | `fc-371af285-53b0a596` |
| `product_policy.joblib` SHA256 | `a26a9e6e…` | `371af2854852a049bee1c8de1ee30bef3358db11f65304084bfdf7c1bf29d850` |
| `issue_stage.joblib` SHA256 | `c6d134af…` | `53b0a596bb28db52f340d60dd2fbbc060a1abf724055741d8a0ec857344d76b1` |
| `reports/v2/baseline/model.joblib` SHA256 | `1fbfe7db…2e25` | `d96b660c1e6126db39a49945f82fa30907909787ef58bbd344fa306c0dd95adc` |
| Python | 3.13.17 | 3.13.18 |
| scikit-learn / numpy / pandas / scipy | 1.9.1 / 2.5.3 / 3.0.5 / 1.18.1 | aynı (`requirements-lock.txt`) |

Eski SHA256 değerleri yeni dosyalara atanmadı. Yeni dosyalar kendi SHA256 değerleriyle yeni bir
[`MANIFEST.json`](MANIFEST.json) ile yükleniyor. Backend'in güvenlik denetimi değişmedi: manifestte yazan SHA dosyayla
uyuşmazsa yükleme reddediliyor. Denendi: manifestteki SHA eski değere (`a26a9e6e…`) çevrilince ya da dosyaya tek bayt
eklenince `ModelIntegrityError` alındı.

## 2. Yeniden üretim: veri birebir, dosya baytları farklı

- 21 CFPB arşiv zip'i ve `narratives_all`, `subset` (v1, seed 42), `subset_v2`, `val2021_full` dosyalarının hepsi
  [DATA.md](../../DATA.md)'deki SHA256 değerleriyle aynı.
- Betiklerin yeniden ürettiği bütün rapor JSON/CSV dosyaları depodakilerle aynı. Yalnızca süre alanları, Python sürümü
  ve model dosyası SHA'sı farklı (`verify_model_release.py --regenerated`).
- Aynı ortamda ikinci bir sıfırdan eğitim aynı SHA256'ları verdi. Fark rastgelelikten gelmiyor.
- Model dosyalarının baytları farklı. Olası neden Python yama sürümü ve işlemci farkı. Eski dosya artık olmadığı için
  kesin kanıtlanamadı. Python 3.13.17 bu ortama kurulamadı.

## 3. Model dosyası denetimleri ([verification.json](verification.json), 78/78 geçti)

`python scripts/verify_model_release.py --models models --regenerated <yeniden üretilen reports/>`

| Grup | Denetim | Sonuç |
|---|---|---|
| Köken | Backend'in kendi yükleme yolu (MANIFEST + SHA256); manifest SHA = dosya SHA | ✅ |
| Veri sürümü | `subset_v2` SHA256 `19ecbf9d…1c46` (manifest ve yerel dosya) | ✅ |
| Kütüphaneler | scikit-learn, numpy, pandas ve scipy `requirements-lock.txt` ile aynı | ✅ |
| Kalibrasyon | `isotonic`, eşik kuralı `conservative_ucb (global)` | ✅ |
| Eşik | 0,83; %5 hedefi yalnızca ürün hatası için | ✅ |
| Sınıf sırası | 9 ürün, raporlardaki karışıklık matrisi sırası ve manifest ile aynı; kalibratörün sırası aynı | ✅ |
| Eğitim parametreleri | Taban model: TF-IDF (1-2 gram, min_df 3, 200 bin) + LR (C 4, balanced). Sorun modelleri: TF-IDF (min_df 2, 100 bin) + LR | ✅ |
| Taban model | Politikanın içindeki model = `reports/v2/baseline/model.joblib` (sözlük, idf ve katsayı parmak izi) | ✅ |
| Sorun sınıfları | Eğitim verisinden yeniden hesaplanan sorun uzayı (en az 30 kayıt) ve manifest ile aynı; 43.893 eğitim satırı | ✅ |

## 4. Davranış: test kümesi (2022–2025, 43.934 kayıt) ve raporlar

Sayılar yeni modellerle sıfırdan hesaplandı ve depodaki raporlarla karşılaştırıldı. Tolerans 1e-12, yani birebir.

| Ölçüm | Rapor | Yeni model | Kaynak |
|---|---|---|---|
| Taban model accuracy / macro-F1 / ECE | 0,8427 / 0,7405 / 0,0625 | aynı | `reports/v2/baseline/metrics.json` |
| Isotonic politika accuracy / macro-F1 / ECE / Brier | 0,8500 / 0,7397 / 0,1037 / 0,2515 | aynı | `reports/v2/phase2/phase2_results.json` |
| 0,83'te otomatik ürün kuyruğu | 17.230 kayıt (%39,2) | aynı | `reports/phase5/phase5_eval.json` |
| Otomatik kısımdaki ürün hatası | %3,59 | aynı | aynı |
| Top-1 / Top-3 sorun, doğru ürünle | 0,564 / 0,929 | aynı | aynı |
| Top-1 / Top-3 sorun, tahmin edilen ürünle | 0,488 / 0,802 | aynı | aynı |
| Yıllara göre (2022–2025) bütün satırlar | | aynı | aynı |

Ek olarak Aşama 5'in [API örnekleri](../phase5/API_ORNEKLERI.md) aynı betikle (`scripts/api_demo.py`) yeni modellere
karşı yeniden alındı. Elle yazılmış 3 metnin ürün, güven, karar, alternatifler, Top-3 öneri ve skorları birebir aynı çıktı.
Tek farklar model sürümü adı, zaman damgaları ve Aşama 6'da `/history` yanıtına eklenen `actors` alanı. Bu rapor
dosyası değiştirilmedi.

## 5. Uçtan uca test: gerçek modeller + PostgreSQL 16 + FastAPI + React ([e2e/](e2e/), 39/39 geçti)

Ortam: PostgreSQL 16.15, boş veritabanı, `uvicorn` (gerçek modeller, SHA doğrulamalı yükleme), `npm run dev` (Vite proxy),
Chromium (Playwright). Betik: `scripts/e2e/real_models_e2e.mjs`. Yalnızca arayüzdeki elle yazılmış demo metinleri kullanıldı.

| Senaryo | Sonuç |
|---|---|
| Yanlış token reddedilir; token localStorage, sessionStorage ya da çereze yazılmaz | ✅ |
| Intake: Dashboard model sürümünü gösterir; Uzman İnceleme menüsü yok | ✅ |
| 3 demo metin: arayüzdeki ürün, karar ve Top-3, API ile aynı; sorun önerilerinde yüzde yok | ✅ |
| Kayıt: eşik üstü (Konut kredisi, güven 0,8965) doğrudan ürün kuyruğuna; eşik altı iki kayıt (0,5116 ve 0,3815) ürün incelemesine | ✅ |
| Intake metni ve geçmişi göremez (`narrative` null, `/history` 403), uzman kuyruğuna 403 | ✅ |
| Uzman Dashboard sayaçları = `GET /queues` (başlangıçta ve sonda) | ✅ |
| Ürün incelemesinde sorun formu kapalı; ürün değişince önizleme Top-3 = API (kaydedilmeden) | ✅ |
| Ürün düzeltmesinden sonra Top-3 yeni ürüne göre yeniden hesaplanır ve önizlemeyle aynıdır | ✅ |
| İki adımlı sorun seçimi; tamamlanan kayıt kilitli; ikinci sorun ya da ürün kararı 409 | ✅ |
| Geçmiş: gönderim → tahmin → uzmana → yeniden öneri → düzeltme → seçim → tamamlandı; uzman adı görünür | ✅ |
| Otomatik atanmış kayıtta Top-3'ün 2. önerisi seçildi; sıra (2) ve `AUTO_ASSIGNED_TO_PRODUCT_QUEUE` kaydedildi | ✅ |
| Model İzleme deney sonuçlarını "çevrimdışı deney" olarak ayrı gösterir | ✅ |
| 390 px mobilde dört ekranda yatay taşma yok | ✅ |

Ek olarak: pytest 71/71 geçti (SQLite). Daha önce bilerek atlanan gerçek model testi de bu kez çalıştı ve geçti.
PostgreSQL 16 ile API ve güvenlik testleri 23/23 geçti.

## 6. Karşılaşılan farklılıklar

1. **Model dosyası SHA256'ları farklı** (bölüm 2). Davranış, parametreler ve bütün sonuçlar aynı.
2. **Aşama 5 rapor tanımı:** "tahmin edilen ürünle Top-k" isabeti, ürünün de doğru olmasını şart koşuyor. Doğrulama
   betiği ilk denemede bu şartı uygulamadığı için daha yüksek değer buldu. Betik raporun tanımına göre düzeltildi ve
   sonuçlar aynı çıktı. Model kaynaklı bir fark değil.
3. **PNG grafikler** bayt düzeyinde farklı (çizim/sıkıştırma). Dayandıkları sayılar aynı. Depodaki grafikler değiştirilmedi.

## 7. Bu belgenin kapsamı dışında kalanlar

- Model dosyaları GitHub'a yüklenmedi. Proje dosyalarında: `fincomplaint-ai-modeller-aday/`.
- `docs/` ve Aşama 1–5 raporları değiştirilmedi. Yeni sürümü resmî kabul ederken `reports/phase5/API_ORNEKLERI.md`
  içindeki sürüm adının güncellenip güncellenmeyeceği ayrı bir karardır.
- Uçtan uca betik gerçek model gerektirdiği için CI'da çalışmaz.
