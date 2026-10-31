# Veri kaynağı ve sürümü

## Ana kaynak: CFPB Consumer Complaint Database Narratives Archive (FOIA)

- Sayfa: https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/
- Kapsam: 1 Aralık 2011 – 14 Ağustos 2026 arasında yayımlanmış tüm şikâyetler, metinler dahil
- Dosyalar: `https://files.consumerfinance.gov/f/documents/CCDB_Export_<n>_<dönem>.zip`, 21 zip, toplam ~1,43 GB
- Sunucudaki tarih (Last-Modified): 14 Eylül 2026; sayfanın son güncellenmesi 14 Eylül 2026
- İndirme tarihi: 30 Ekim 2026 (`python scripts/fetch_archive.py`, SHA256 değerleri `data/raw/SHA256SUMS`)
- Lisans: ABD federal hükümet verisi, kamu malı

Neden bu arşiv: CFPB 14 Ağustos 2026'dan sonra ana veritabanında şikâyet metni yayımlamıyor.
30 Ekim 2026'da indirilen güncel `complaints.csv.zip` dosyasında (18.792.616 kayıt) **metin sütunu hiç yok**,
arama API'si de metin döndürmüyor. Metinli veri yalnızca bu arşivde.

| | Değer |
|---|---|
| Arşivdeki toplam kayıt | 17.533.918 |
| Metni olan kayıt | 3.851.415 (tekil Complaint ID) |
| Metinli kayıtların tarih aralığı | 2015-03-19 – 2026-08-11 |

Sütunlar: Date received, Product, Sub-product, Issue, Sub-issue, Consumer complaint narrative,
Company public response, Company, State, ZIP code, Tags, Submitted via, Date sent to company,
Company response to consumer, Timely response?, Complaint ID.

## Karşılaştırma kaynağı: güncel tam döküm

- `https://files.consumerfinance.gov/ccdb/complaints.csv.zip`, Last-Modified 30 Ekim 2026 09:16 GMT, 360.529.117 bayt
- Yalnızca etiket değişimi kontrolü için kullanılıyor (`scripts/check_label_changes.py`)

## Kaggle

Kaggle'daki CFPB kopyaları üçüncü kişilerin eski anlık görüntüleri; resmî kaynak doğrudan erişilebildiği için kullanılmadı.

## GitHub'a gitmeyenler

`data/` klasörünün tamamı (ham zip'ler, 1,6 GB'lık `narratives_all.parquet`, `subset.parquet`) ve
`reports/*/model.joblib` `.gitignore` içinde. Aynı veri yukarıdaki betiklerle yeniden üretilir.

## Yeniden üretilebilirlik

| Öğe | Değer |
|---|---|
| Alt küme örneklemesi (`make_subset.py --seed`) | 42 (her yıl için `DataFrame.sample(random_state=42)`) |
| Rastgele bölme deneyi (`train_test_split`) | `random_state=42`, sınıf oranına göre katmanlı |
| Zaman bölmesi | Rastgelelik yok: eğitim ≤ 2020-12-31, doğrulama 2021, test 2022-01-01 → 2025-12-31 |
| Lojistik Regresyon | `lbfgs` çözücüsü deterministik, rastgele tohum kullanmıyor |
| Tekrar temizliği | Tarih ve Complaint ID'ye göre sıralanıp aynı temiz metnin en erken kaydı tutuluyor (deterministik) |
| `data/subset.parquet` SHA256 | `b65b750eabca50daa6302288f5eb25096622cda17e559d22d510ede2b1ea50ca` |
| `reports/baseline/model.joblib` SHA256 | `17b7426878d2d9db5677cba9bafcd3684663db073bd0702263bbf081055fc87e` |
| Paket sürümleri | `requirements-lock.txt` (Python 3.13.17) |

Arşiv zip'lerinin SHA256 değerleri `scripts/fetch_archive.py` ile `data/raw/SHA256SUMS` dosyasına yazılır:

```
9d4fabeb5db925ce4303e81ab448f44531303a995aec1a935abc09156f2fc533  CCDB_Export_1_December_2011_through_April_2018.zip
4b33ffc92fa0236836228c5618b7247f0f59ffef35760a45175c858a0d5aaf45  CCDB_Export_2_May_2018_through_April_2021.zip
b8b195ff7d6b8e137bd0f37d13d90c0efb4f216c08dff3c4af91f02af3756130  CCDB_Export_3_May_2021_through_October_2022.zip
547e8bdb07961861d4bacabff74fd2dd7358c04d225b492b286c37920cb39921  CCDB_Export_4_November_2022_through_August_2023.zip
993747363e52239e4762b804662d7f604f976a139de4f729f613329d3d8c7206  CCDB_Export_5_September_2023_through_March_2024.zip
c8a6fb0d98287958e2c19b47e1a4211c4e43225d27123a3ca08d730a2b4ae0a5  CCDB_Export_6_April_2024_through_July_2024.zip
f053000c342bfd08bc6f8f382290f623e34b166cb56760c0726ed15e296a6d74  CCDB_Export_7_August_2024_through_October_2024.zip
24b3326a954c0edeff33318b157d12eef5a59547f6f274f9236f1ceaba988a74  CCDB_Export_8_November_2024_through_December_2024.zip
11c18bb0973eed8f5e4f66e2979346af0671a3aefcb5a6b9eec73009d53cff64  CCDB_Export_9_January_2025_through_February_2025.zip
356822a5e9f295398f2e75bfff25b4760365845432c31e87e689be2c2c0c88ef  CCDB_Export_10_March_2025_through_April_2025.zip
b7c8475a183e5a01f72aec794d6bc9d8a12a98cce272b3b406d9a0b067479adb  CCDB_Export_11_May_2025_through_June_2025.zip
dcc75521581b124f13d6d4b62c2947ccd06a017a09b1dfa7ddeb2d73548554fa  CCDB_Export_12_July_2025_through_August_2025.zip
4a48c4e32ab78d8b1c3c910c4e14a62cd9fb50355e60708c1f85e5601858bc9f  CCDB_Export_13_September_2025_through_October_2025.zip
44fd05c01c9e90ae1abd6e0659898ec7362e7a6a53740e6b18a8d0a0ff3749e7  CCDB_Export_14_November_2025_through_December_2025.zip
437eee7adcc3e4342d1eafd8d716c4ef149e29c6a68c5ce3c379d1dc82c14b22  CCDB_Export_15_January_2026_through_February_2026.zip
0d337dac973d1fdf874c1d9cd5909502bb29a71334543572f0b1aedcd5a58d24  CCDB_Export_16_March_2026.zip
6f2ef5624c1bd76abcf2d39f693a0571c91fc8c08edf4dd7338516a3f913b30c  CCDB_Export_17_April_2026.zip
311fe537afac63230d52f41529bb91361ce5a9844d7450866538bb0456bceade  CCDB_Export_18_May_2026.zip
3021c8af9eeed4971a92f15be21c7ce08cf3c1337151de255e5b12bf782049df  CCDB_Export_19_June_2026.zip
aafebbaaf0962c3d29532411ac2133c01bae830b7ea6ed1931a6e42278437d18  CCDB_Export_20_July_2026.zip
c64b8147b499d6236d7d591bfdbe8db45af80694a1afb6bd6a739f2789b8b2b1  CCDB_Export_21_August_2026.zip
```

## Veri sürümleri

| Sürüm | Dosya | SHA256 | Satır | Etiket kuralı | Sonuçlar |
|---|---|---|---|---|---|
| v1 | `data/subset.parquet` | `b65b750eabca50daa6302288f5eb25096622cda17e559d22d510ede2b1ea50ca` | 99.000 | `PRODUCT_MAP` | `reports/baseline/`, `reports/phase2/`, `reports/validation/` |
| v2 | `data/subset_v2.parquet` | `19ecbf9d864283430cca7b9df8d977849386ea3772d9d8a4e6420810e33f1c46` | 98.791 | `PRODUCT_MAP` + `SUB_PRODUCT_OVERRIDES_V2` | `reports/v2/` |

v2, v1'in aynı satırlarından `python scripts/relabel_subset.py` ile üretilir (ayrıntı: `reports/v2/data_manifest.json`).
v2 modeli `reports/v2/baseline/model.joblib` SHA256 `1fbfe7db5633c615f6e676453f4f07b8603102cec898f2444152cc2a92de2e25`.

v1 sonuçlarını yeniden üretmek için betiklere v1 argümanları verilir, örneğin:
`python scripts/train_baseline.py --data data/subset.parquet --label-version v1 --out reports/baseline`.
Betiklerin varsayılanları artık v2'dir ve çıktıları `reports/v2/` altına yazar; v1 çıktılarının üzerine yazmaz.

Bilinçli olarak değiştirilmeyen eşlemeler: ön ödemeli kartlar kredi kartı sınıfında; "Vehicle loan or lease / Title loan"
(29 kayıt) taşıt kredisinde; "Credit reporting… / Conventional home mortgage" (1 kayıt) kredi raporunda.

## Genişletilmiş doğrulama verisi: val2021_full (Aşama 4)

Yalnızca kalibrasyon ve eşik/yöntem seçimi için. Eğitim (2017–2020 alt kümesi) ve test (2022–2025 alt kümesi)
değişmedi. Üretim: `python scripts/build_valid2021.py`; ayrıntılar `reports/phase4/valid2021_manifest.json`.

| Adım | Kayıt |
|---|---|
| Arşivde 2021 tarihli metinli kayıt | 203.570 |
| v2 etiketiyle eşlenen ve temiz metni ≥ 20 karakter | 203.041 |
| Tekrar temizliği (2017–2025 havuzunda aynı temiz metnin en erken kaydı tutulur) | −38.883 (3.883'ü 2017–2020'deki bir metnin kopyası) |
| Eğitim/test alt kümesiyle çakışma (Complaint ID, ham metin, temiz metin, yalnız harf/rakam metin) | −71 (hepsi yalnız harf/rakam ölçütünde; diğer üç ölçütte 0) |
| **Sonuç** | **164.087** |

- Kaynak `data/narratives_all.parquet` SHA256 `df140118653ca94ebfa978c484d8ad36868edae4d7ae65ddc9fdfd89d58e15f1`
- `data/val2021_full.parquet` SHA256 `f9028a7e2f3fae65c7b5b17df36d1b510f3db885df1afa41139bd00cb8088a43`
- Eğitim/test için kullanılan `data/subset_v2.parquet` SHA256 `19ecbf9d…1c46` (değişmedi)
- Eski 11.000'lik 2021 doğrulamasının 10.957 kaydı yeni kümede de var. Kalan 7 kayıt, v2 etiketiyle havuza giren
  daha erken bir kaydın metin kopyası olduğu için düştü.
- Eksik alan: ürün, alt ürün, sorun ve metin %0; alt sorun %14,9 (bazı ürünlerde CFPB alt sorun sormuyor).
- Sınıf dağılımı eski 2021 örneklemiyle neredeyse aynı (en büyük fark 0,23 puan: banka hesabı %7,32 → %7,55).
- Aşama 4'te bu küme ürün katmanlı olarak rastgele ikiye bölünür (seed 42): A yarısı (82.043) kalibratörler,
  B yarısı (82.044) eşik seçimi.
