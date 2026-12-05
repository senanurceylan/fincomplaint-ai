# Backend kurulumu ve yeniden üretim

Bu belge, FinComplaint AI backend'ini yerel makinede sıfırdan kurmayı anlatıyor. Model dosyaları ve veri GitHub'da
yok. Hepsi resmî CFPB arşivinden aşağıdaki komutlarla yeniden üretiliyor.

## 1. Ortam

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # birebir sürümler: requirements-lock.txt
export PYTHONPATH=src
```

PostgreSQL 16 (macOS: `brew install postgresql@16`, Ubuntu: `apt install postgresql-16`):

```bash
createuser fincomplaint --pwprompt
createdb -O fincomplaint fincomplaint
export FINCOMPLAINT_DATABASE_URL=postgresql+psycopg://fincomplaint:<parola>@localhost:5432/fincomplaint
```

Parolayı ve tokenları bir `.env` dosyasında tutuyorsan bu dosyayı commit'leme.

## 2. Modeller

Resmî model sürümü: **`fc-371af285-53b0a596`**. Doğrulama: [MODEL_SURUM_DOGRULAMA.md](../reports/model_release/MODEL_SURUM_DOGRULAMA.md).

| Dosya | SHA256 |
|---|---|
| `product_policy.joblib` | `371af2854852a049bee1c8de1ee30bef3358db11f65304084bfdf7c1bf29d850` |
| `issue_stage.joblib` | `53b0a596bb28db52f340d60dd2fbbc060a1abf724055741d8a0ec857344d76b1` |

İki yol var:

**A. Hazır paket (önerilen).** Proje dosyalarındaki `fincomplaint-models-fc-371af285-53b0a596.zip` paketini indir
ve içindeki `KURULUM_MAC.md` talimatını izle. Paket GitHub'da değildir. Özetle:

```bash
unzip fincomplaint-models-fc-371af285-53b0a596.zip
cd fincomplaint-models-fc-371af285-53b0a596 && shasum -a 256 -c SHA256SUMS
cp models/* <repo>/models/
python -m fincomplaint.api.cli check-models models      # "SHA256 doğrulandı. Sürüm fc-371af285-53b0a596 ..."
```

`models/MANIFEST.json`, depodaki [reports/model_release/MANIFEST.json](../reports/model_release/MANIFEST.json) ile aynı olmalı.

**B. Sıfırdan yeniden üretim** (aşağıdaki 2.1). Aynı sürümleri (`requirements-lock.txt`) kullan.
Dosya baytları Python yama sürümüne ve işlemciye göre değişebilir. Bu durumda `check-models` yeni manifestle geçer ama
sürüm adı farklı çıkar. Yeni dosyaları kullanmadan önce `python scripts/verify_model_release.py` ile sonuçların
raporlarla aynı olduğunu doğrula.

### 2.1 Veri ve modellerin yeniden üretimi

M2 MacBook 16 GB'ta sorunsuz çalışması beklenir. Süreler bu projedeki bulut makinesinde ölçüldü.

```bash
python scripts/fetch_archive.py          # 21 CCDB_Export zip (~1,4 GB), SHA256: data/raw/SHA256SUMS ve DATA.md
python scripts/build_dataset.py          # data/narratives_all.parquet
python scripts/make_subset.py            # data/subset.parquet (v1), SHA256 DATA.md'de
python scripts/relabel_subset.py         # data/subset_v2.parquet, SHA256 19ecbf9d…1c46
python scripts/train_baseline.py         # reports/v2/baseline/model.joblib (ürün modeli)
python scripts/class_threshold_experiment.py   # reports/v2/decision_main/decision_policy.joblib (isotonic, eşik 0,83)
python scripts/export_models.py          # models/ + MANIFEST.json (~3 dk)
python -m fincomplaint.api.cli check-models    # SHA256 doğrulaması
```

`models/` klasöründe şu dosyalar oluşur:

| Dosya | İçerik |
|---|---|
| `product_policy.joblib` | Ürün modeli + isotonic kalibratör + eşik 0,83 (Aşama 2–3 baseline) |
| `issue_stage.joblib` | Her ürün için sorun modeli (2017–2020 eğitim verisi) |
| `MANIFEST.json` | SHA256 değerleri, kod commit'i, scikit-learn sürümü, sınıf listeleri |

### Model yükleme güvenliği

`.joblib` dosyaları pickle tabanlıdır ve yüklenirken kod çalıştırabilir. Backend bu yüzden yalnızca şu koşulları
sağlayan dosyaları yükler (`src/fincomplaint/api/engine.py`):

1. `FINCOMPLAINT_MODEL_DIR` klasörünün içinde olmalı (`../` ile dışarı çıkılamaz).
2. `MANIFEST.json` içinde adı geçmeli.
3. SHA256 değeri manifest'tekiyle birebir aynı olmalı.

Bunlardan biri tutmazsa uygulama başlamaz. Başkasından gelen `.joblib` dosyasını hiçbir zaman yükleme. Modeli
kendi makinende `export_models.py` ile üret. Aynı scikit-learn sürümünü kullan (`requirements-lock.txt`).

## 3. Veritabanı ve kullanıcılar

```bash
python -m fincomplaint.api.cli init-db
python -m fincomplaint.api.cli create-user yonetici admin
python -m fincomplaint.api.cli create-user giris intake
python -m fincomplaint.api.cli create-user uzman expert
```

Her komut tokenı yalnızca bir kez yazdırır. Veritabanında tokenın sadece SHA256 özeti saklanır.

| Rol | Yetkiler |
|---|---|
| `intake` | Şikâyet gönderir, analiz ister, kendi gönderdiği şikâyetin durumunu görür (metin hariç) |
| `expert` | Kuyrukları görür, ürünü onaylar/düzeltir, sorunu seçer, geçmişi görür |
| `admin` | Her şey, ayrıca `POST /users` |

## 4. Çalıştırma

```bash
export FINCOMPLAINT_MODEL_DIR=models
uvicorn fincomplaint.api.main:app --host 127.0.0.1 --port 8000
```

Etkileşimli API belgesi: http://127.0.0.1:8000/docs. Örnek istekler: `reports/phase5/API_ORNEKLERI.md`
(`FC_INTAKE_TOKEN=… FC_EXPERT_TOKEN=… python scripts/api_demo.py`).

## 5. Testler

```bash
python -m pytest -q                                   # SQLite (bellek içi), yerel model yoksa gerçek model testi atlanır
TEST_DATABASE_URL=postgresql+psycopg://fincomplaint:<parola>@localhost:5432/fincomplaint_test \
  python -m pytest -q tests/test_api.py tests/test_engine_security.py
```

GitHub Actions iki adımda çalışır: önce SQLite ile bütün testler, sonra PostgreSQL 16 servisiyle API testleri.

Gerçek modellerle uçtan uca test (CI'da çalışmaz). Boş veritabanı, çalışan backend (8000) ve `npm run dev` (5173) gerekir:

```bash
FC_INTAKE_TOKEN=… FC_EXPERT_TOKEN=… FC_ADMIN_TOKEN=… FC_E2E_OUT=e2e-output node scripts/e2e/real_models_e2e.mjs
```

Playwright kurulu değilse: `cd frontend && npm i --no-save playwright && npx playwright install chromium`, sonra
betiği `NODE_PATH=frontend/node_modules` ile çalıştır.

## Gizlilik

- Ham şikâyet metinleri yalnızca yerel PostgreSQL'de durur. Liste uç noktaları metni döndürmez, `intake` rolü metni
  göremez, uygulama metni log'a yazmaz.
- `data/`, `models/`, `*.joblib`, `*.parquet` `.gitignore`'da. `tests/test_repo_hygiene.py` bunları CI'da da denetler.
