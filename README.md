# FinComplaint AI

CFPB (ABD Tüketici Finansal Koruma Bürosu) şikâyet metinlerinden şikâyetin hangi finansal ürünle ilgili olduğunu tahmin eden, emin olmadığı durumlarda uzmana yönlendiren sistem. Fırat Üniversitesi Yazılım Mühendisliği bitirme projesi.

## Resmî model sürümü (kararlı temel sürüm)

| | |
|---|---|
| Model sürümü | **`fc-371af285-53b0a596`** (5 Aralık 2026'da resmî temel model olarak kabul edildi) |
| Kararlı kod sürümü | etiket [`v0.7.0`](https://github.com/senanurceylan/fincomplaint-ai/releases/tag/v0.7.0) |
| Doğrulama raporu | [reports/model_release/MODEL_SURUM_DOGRULAMA.md](reports/model_release/MODEL_SURUM_DOGRULAMA.md) |
| Manifest (SHA256) | [reports/model_release/MANIFEST.json](reports/model_release/MANIFEST.json) |
| Politika | TF-IDF + Lojistik Regresyon, isotonic kalibrasyon, ürün eşiği 0,83 (%5 ürün hatası hedefi); sorunu her zaman uzman seçer |

Bu sürüm, depodaki betiklerle aynı veri (SHA256 birebir) ve aynı ayarlarla yeniden üretildi. Test (2022–2025) sonuçları
Aşama 1–5 raporlarıyla birebir aynı: 78/78 denetim ve gerçek model + PostgreSQL + arayüz uçtan uca testi 39/39.
Model dosyalarının baytları önceki sürümden (`fc-a26a9e6e-c6d134af`) farklı. Aşama 1–5 raporlarında geçen eski sürüm
adı tarihsel kayıt olarak bırakıldı. Model dosyaları GitHub'da yok; kurulum için [docs/BACKEND_KURULUM.md](docs/BACKEND_KURULUM.md#2-modeller).

```bash
python scripts/verify_model_release.py --models models      # sürüm doğrulaması (veri ve models/ gerekir)
node scripts/e2e/real_models_e2e.mjs                         # gerçek modelle uçtan uca test (çalışan backend + frontend)
```

## Aşama 1: CFPB verisi ve temel model

Sonuçlar: [reports/ASAMA1_SONUCLAR.md](reports/ASAMA1_SONUCLAR.md) · Doğrulama: [reports/ASAMA1_DOGRULAMA.md](reports/ASAMA1_DOGRULAMA.md) · Veri kaynağı ve sürümü: [DATA.md](DATA.md)

```bash
pip install -r requirements.txt
python scripts/fetch_archive.py          # CFPB FOIA metin arşivi, 21 zip (~1,4 GB) -> data/raw/
python scripts/build_dataset.py          # metinli 3,85 milyon kayıt -> data/narratives_all.parquet
python scripts/make_subset.py            # tekrar temizliği + 2017-2025, yıl başına 11.000 -> data/subset.parquet
python scripts/train_baseline.py         # TF-IDF + Lojistik Regresyon, zaman ve rastgele bölme
curl -o data/complaints_current.csv.zip https://files.consumerfinance.gov/ccdb/complaints.csv.zip
python scripts/check_label_changes.py    # arşiv etiketleri güncel dökümle aynı mı?
python scripts/validate_phase1.py        # sayılar, kümeler arası tekrar, yıl bazlı sonuç, kaydet/yükle testi
python -m pytest -q                      # duman testleri (yapay veri, sonuç üretmez)
```

`scripts/download.py` (arama API'si) artık metin döndürmüyor; CFPB 14 Ağustos 2026'da metin yayımını durdurdu.
`scripts/cfpb_ornek_hazirla.py` arşiv zip'leri elle indirildiğinde yerel makinede örneklem çıkarmak için.

## Aşama 2: Güvenilir tahmin ve uzman inceleme

Sonuçlar: [reports/ASAMA2_SONUCLAR.md](reports/ASAMA2_SONUCLAR.md)

```bash
python scripts/phase2_calibration.py     # 4 kalibrasyon yöntemi, eşik seçimi (yalnızca 2021), AUTO_ROUTE / HUMAN_REVIEW
```

```python
from fincomplaint.decision import DecisionPolicy
policy = DecisionPolicy.load("reports/v2/decision_main/decision_policy.joblib")  # isotonic, eşik 0,83
policy.decide(["My car loan servicer charged me a late fee although I paid on time"])
# -> label, confidence, decision (AUTO_ROUTE veya HUMAN_REVIEW)
```

## Veri v2: etiket düzeltmesi

Sonuçlar: [reports/v2/ETIKET_V2_SONUCLAR.md](reports/v2/ETIKET_V2_SONUCLAR.md). Betiklerin varsayılanları v2'dir.

```bash
python scripts/relabel_subset.py         # v1 satırları, v2 etiketleri -> data/subset_v2.parquet
python scripts/train_baseline.py         # -> reports/v2/baseline
python scripts/validate_phase1.py        # -> reports/v2/validation
python scripts/phase2_calibration.py     # önceden tanımlı seçim ölçütü -> reports/v2/phase2
python scripts/compare_versions.py       # v1 ↔ v2 -> reports/v2/comparison_v1_v2.json
```

## Kalibrasyon kararı ve sınıf başına eşik deneyi

Ana yöntem isotonic (global temkinli eşik 0,83), temperature karşılaştırma modeli. Sınıf başına eşik yalnızca deney:
[reports/v2/class_thresholds/SINIF_ESIK_DENEYI.md](reports/v2/class_thresholds/SINIF_ESIK_DENEYI.md).
Git geçmişi incelemesi: [reports/GIT_GECMISI_INCELEME.md](reports/GIT_GECMISI_INCELEME.md).

```bash
python scripts/class_threshold_experiment.py   # -> reports/v2/class_thresholds, ana politika reports/v2/decision_main
```

## Aşama 3: Sorun (Issue) ve iki aşamalı sınıflandırma

Sonuçlar: [reports/phase3/ASAMA3_SONUCLAR.md](reports/phase3/ASAMA3_SONUCLAR.md)

```bash
python scripts/phase3_issue.py           # sorun uyumlaştırma, ürün -> sorun modeli, düz model karşılaştırması
```

## Aşama 4: Uçtan uca iki aşamalı karar (ürün + sorun birlikte)

Sonuçlar: [reports/phase4/ASAMA4_SONUCLAR.md](reports/phase4/ASAMA4_SONUCLAR.md)

```bash
python scripts/build_valid2021.py        # 2021'in tamamı (164.087 kayıt), yalnızca kalibrasyon ve eşik seçimi için
python scripts/check_issue_mapping.py    # sorun adı eşlemelerinin tarih ve alt ürün kanıtı
python scripts/phase4_joint_decision.py  # A/B/C/D yöntemleri, yıl bazında test, duyarlılık analizi
```

Sonuç: ürün + sorun çiftinde %5 hata hedefi 2021 doğrulamasında hiçbir yöntemle sağlanamadı. Bu yüzden seçilen
politika tüm şikâyetleri uzmana gönderiyor. En iyi kalibre edilen ortak güven C2 (meta-model): testte ECE 0,024.
Eski ürün politikasının otomatik yönlendirdiği kayıtlarda ortak hata %44,1.

## Aşama 5: Kademeli insan denetimli sistem ve backend (FastAPI + PostgreSQL)

Sonuçlar: [reports/phase5/ASAMA5_SONUCLAR.md](reports/phase5/ASAMA5_SONUCLAR.md) ·
Kurulum: [docs/BACKEND_KURULUM.md](docs/BACKEND_KURULUM.md) ·
Örnek istekler: [reports/phase5/API_ORNEKLERI.md](reports/phase5/API_ORNEKLERI.md)

Ürün güveni eşiği geçerse şikâyet yalnızca ürün kuyruğuna otomatik atanır; geçmezse ürünü uzman belirler. Sorunu her
zaman uzman seçer, model Top-3 önerir. Uzman ürünü değiştirirse öneriler yeni ürüne göre yeniden hesaplanır.
Eşik ve %5 hedefi yalnızca ürün hatası içindir.

```bash
python scripts/export_models.py          # models/ + SHA256 manifest (GitHub'a gitmez)
python scripts/phase5_cascade_eval.py    # Top-1/Top-3, ürün kuyruğu, ayrı yeniden kalibrasyon deneyi
uvicorn fincomplaint.api.main:app        # PYTHONPATH=src, FINCOMPLAINT_DATABASE_URL, FINCOMPLAINT_MODEL_DIR
```

Ölçülenler:
- **Doğruluk, macro-F1:** az görülen ürünlerde de başarılı mı?
- **ECE (kalibrasyon hatası):** model "%90 eminim" dediğinde gerçekten %90 doğru mu?
- **Kapsam:** hata ≤ %5 kalacak şekilde şikâyetlerin yüzde kaçı otomatik yönlendirilebiliyor, kaçı uzmana gidiyor? Eşik doğrulama yılında (2021) seçilir, testte (2022-2025) ölçülür.
- **Zaman kayması:** aynı model rastgele bölmede ve "geçmişle eğit, geleceği test et" bölmesinde karşılaştırılır; yıllara göre doğruluk raporlanır.

## Aşama 6: Web arayüzü (React + TypeScript)

Kurulum, MacBook'ta backend ile birlikte çalıştırma ve güvenlik notları: [docs/FRONTEND_KURULUM.md](docs/FRONTEND_KURULUM.md).

```bash
cd frontend && npm ci && npm run dev     # http://127.0.0.1:5173, /api -> http://127.0.0.1:8000
npm run typecheck && npm run lint && npm test && npm run build
python scripts/build_research_json.py    # Model İzleme ekranının raporlardan üretilen statik JSON'u
```

Dört ekran: Dashboard (canlı kuyruklar, rol bazlı), Şikâyet Analizi, Uzman İnceleme ve Model İzleme (Aşama 1–5'in
raporlanmış ölçümleri, canlı veriden ayrı). Arayüz sorun etiketini hiçbir zaman otomatik kesinleştirmez.
