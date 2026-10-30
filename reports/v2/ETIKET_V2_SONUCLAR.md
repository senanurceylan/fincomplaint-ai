# Etiket düzeltmesi (veri v2) ve yeniden doğrulama

Tüm rakamlar gerçek CFPB verisiyle, 30 Ekim 2026'da üretildi. v1 dosyaları ve sonuçları (`data/subset.parquet`,
`reports/baseline/`, `reports/phase2/`) değiştirilmedi. v2 çıktıları `reports/v2/` altında.

## 1–2. Eşleme hataları: yalnızca 104 kayıt değil

2017–2025 metinli havuzundaki tüm ürün × alt ürün çiftleri tarandı (`prepare.SUB_PRODUCT_OVERRIDES_V2`).
Altı sorunlu çift bulundu. Havuz sayıları tekrar temizliğinden öncedir.

| Ürün / alt ürün | Havuz (2017–25) | Yıllar | v1 etiketi | v2 kararı | Gerekçe |
|---|---|---|---|---|---|
| Consumer Loan / Vehicle loan | 985 | 2017 | Bireysel kredi | **Taşıt kredisi** | 2017 sonrası "Vehicle loan or lease" ürününe taşındı |
| Consumer Loan / Vehicle lease | 202 | 2017 | Bireysel kredi | **Taşıt kredisi** | aynı |
| Credit reporting… / Credit repair services | 2.814 | 2017–2023 | Kredi raporu | **dışlandı** | 2023 sonrası "Debt or credit management" altında (v1'de de dışlanan ürün); yıllar arası tutarsızlık |
| Money transfer… / Debt settlement | 426 | 2017–2023 | Para transferi | **dışlandı** | borç yapılandırma, para transferi değil; 2023 sonrası aynı dışlanan ürün altında |
| Money transfer… / Refund anticipation check | 400 | 2017–2023 | Para transferi | **Bireysel kredi** | 2023 sonrası "Tax refund anticipation loan or check" bireysel kredi altında |
| Prepaid card / Mobile wallet | 12 | 2017 | Kredi kartı | **Para transferi** | sonraki listede "Mobile or digital wallet" para transferi altında |

Bilinçli olarak değiştirilmeyenler (`DATA.md`'de belgelendi): ön ödemeli kartlar kredi kartı sınıfında kalıyor
(CFPB 2017–2023 boyunca ikisini tek üründe tutuyor); "Vehicle loan or lease / Title loan" (29 kayıt) CFPB'nin
seçtiği taşıt kredisi ürününde kalıyor; "Credit reporting… / Conventional home mortgage" (1 kayıt) olduğu gibi kalıyor.

## 3. Testler

`tests/test_labels.py`: 12 test. Kapsananlar: tüm hedeflerin 9 sınıftan biri olması, v1'in değişmemesi,
v2'nin yalnızca listelenen çiftleri değiştirmesi, kredi onarımı ve borç yapılandırmanın her dönemde dışlanması,
bilinmeyen sürümde hata verilmesi.

## 4. Veri v2

`scripts/relabel_subset.py`: v1 alt kümesinin **aynı satırları** v2 kurallarıyla yeniden etiketlendi.
Böylece iki sürüm arasındaki tek fark etiketler.

| | v1 | v2 |
|---|---|---|
| Dosya | `data/subset.parquet` | `data/subset_v2.parquet` |
| SHA256 | `b65b750e…50ca` | `19ecbf9d…1c46` |
| Satır | 99.000 | 98.791 |
| Eğitim / doğrulama / test | 44.000 / 11.000 / 44.000 | 43.893 / 10.964 / 43.934 |
| Taşıt kredisi / Bireysel kredi | 2.299 / 1.757 | 2.403 / 1.677 |

Değişen 338 satırın 129'u yeniden etiketlendi, 209'u dışlandı. Dağılım (eğitim / doğrulama / test):
- Vehicle loan + lease → taşıt kredisi: 104 / 0 / 0
- Kredi onarımı dışlandı: 92 / 31 / 58
- Borç yapılandırma dışlandı: 15 / 5 / 8
- Vergi iadesi çeki → bireysel kredi: 11 / 7 / 6
- Mobil cüzdan → para transferi: 1 / 0 / 0

Ayrıntı: `reports/v2/data_manifest.json`.

## 5–6. Sıfırdan yeniden eğitim ve Aşama 1 doğrulaması (v2)

`python scripts/train_baseline.py` (9 dk 24 sn) ve `python scripts/validate_phase1.py`:
- benzersiz ID / ham metin / temiz metin: 98.791 / 98.791 / 98.791
- kümeler arası ortak ID ve ortak metin: 0
- kaydet → yükle: 43.934 tahminin tamamı aynı
- model SHA256 `1fbfe7db…2e25`

## 7. v1 ↔ v2 karşılaştırması

**Kayıtlı sonuçlar** (her sürüm kendi test kümesinde, kalibrasyonsuz model):

| | v1 | v2 |
|---|---|---|
| Test kaydı | 44.000 | 43.934 |
| Accuracy | 0,8421 | 0,8427 |
| Macro-F1 | 0,7390 | 0,7405 |
| ECE (kalibrasyonsuz) | 0,065 | 0,063 |
| Recall: Taşıt kredisi | 0,653 | **0,683** |
| Recall: Bireysel kredi | 0,470 | **0,446** |
| Recall: Para transferi | 0,724 | 0,725 |
| Recall: Kredi raporu | 0,903 | 0,904 |
| Recall: Öğrenci kredisi | 0,860 | 0,854 |

**Aynı test satırları, v2 etiketleriyle** (43.934 kayıt; fark yalnızca eğitim etiketlerinden):

| | v1 modeli | v2 modeli |
|---|---|---|
| Accuracy | 0,8426 | 0,8427 |
| Macro-F1 | 0,7396 | 0,7405 |
| ECE | 0,065 | 0,063 |
| Recall: Taşıt kredisi | 0,653 | 0,683 |
| Recall: Bireysel kredi | 0,465 | 0,446 |
| Macro-F1 2022 / 2023 / 2024 / 2025 | 0,732 / 0,740 / 0,735 / 0,736 | 0,735 / 0,742 / 0,731 / 0,736 |

Yorum: düzeltmenin toplam etkisi çok küçük (macro-F1 +0,001). Taşıt kredisi recall'u +3 puan arttı, bireysel kredi
recall'u ise 2 puan düştü. Düzeltme bu sınıfın eğitim örneklerinden 104'ünü taşıt kredisine taşıdı (1.030 → 937),
bireysel kredi artık daha az örnekle öğreniliyor. Bu büyüklükteki farklar tek bir test kümesinde istatistiksel olarak
anlamlı olmayabilir.

**Karar modülü** (temkinli eşik, %5 hata hedefi):

| | v1 (isotonic, eşik 0,83) | v2 (temperature, eşik 0,99) | v2'de isotonic olsaydı (eşik 0,83) |
|---|---|---|---|
| Test ECE / Brier | 0,105 / 0,2533 | **0,049 / 0,2483** | 0,104 / 0,2515 |
| Otomatik yönlendirme | %37,6 | **%11,6** | %39,2 |
| Otomatik kısımdaki hata | %3,5 | %2,0 | %3,6 |

Otomasyon oranındaki büyük düşüş etiket düzeltmesinden değil, **kalibrasyon yönteminin değişmesinden** geliyor
(madde 8). Aynı yöntemle (isotonic) v2'de oran %39,2.

## 8. Isotonic ve temperature: önceden tanımlı ölçüt, yalnızca 2021

Ölçüt v2 deneyleri çalıştırılmadan önce koda yazılıp commit'lendi (`20710b0`, `select_gated`):
1. **Kapı 1:** Hiçbir sınıfın doğrulama recall'u, kalibrasyonsuz modele göre 0,05'ten fazla düşmemeli.
2. **Kapı 2:** Doğrulama macro-F1'i kalibrasyonsuz modelden en fazla 0,005 düşük olabilir.
3. Kapıları geçenler arasından temkinli eşikte doğrulama kapsamı en yüksek olan seçilir. Kapsam farkı 0,01'den azsa Brier skoru düşük olan kazanır.

Not: Ölçüt v2 sonuçlarından önce, ama v1 sonuçlarını gördükten sonra tanımlandı. v1'de isotonic'in bireysel kredi
recall'unu düşürdüğünü biliyordum; kapı 1 bu yüzden eklendi.

| 2021 doğrulama (5 katlı OOF) | Kalibrasyonsuz | Isotonic | Temperature | Sigmoid (referans) |
|---|---|---|---|---|
| Brier | 0,3030 | **0,2980** | 0,3013 | 0,2985 |
| NLL | 0,620 | 0,625 | 0,617 | **0,602** |
| ECE | 0,054 | 0,084 | **0,049** | 0,104 |
| Macro-F1 | 0,7339 | 0,7355 | 0,7339 | 0,7337 |
| En büyük sınıf recall düşüşü | — | **0,101 (Borç tahsilatı)** | 0,000 | 0,143 (Taşıt kredisi) |
| Kapılar | — | **geçmedi** | geçti | geçmedi |
| Temkinli eşik / doğrulama kapsamı | 0,98 / %13,4 | 0,83 / %34,9 | 0,99 / %11,4 | 0,81 / %33,5 |

**Seçilen: temperature.** Isotonic, doğrulamada borç tahsilatı recall'unu 0,743'ten 0,642'ye düşürdüğü için kapı 1'de
elendi. Testte de aynı düşüş görüldü (0,728 → 0,613); bu sonuç seçimde kullanılmadı.
Temperature tahmin sırasını değiştirmiyor, yalnızca güveni ölçekliyor. Bu yüzden kalibrasyonsuz modelle aynı sıralamayı
taşıyor ve %5 hata hedefinde çok daha az kaydı otomatik yönlendirebiliyor.

## 9. Temkinli eşik ve test yılları (v2, temperature, eşik 0,99)

| Test yılı | Kayıt | Otomatik | Hata | Seçici macro-F1 |
|---|---|---|---|---|
| 2022 | 10.963 | %9,7 | %1,0 | 0,988 |
| 2023 | 10.971 | %9,9 | %3,0 | 0,939 |
| 2024 | 11.000 | %10,7 | %2,5 | 0,844 |
| 2025 | 11.000 | %15,9 | %1,6 | 0,967 |
| **Tümü** | **43.934** | **%11,6** | **%2,0** | **0,947** |

Testte 5.075 AUTO_ROUTE, 38.859 HUMAN_REVIEW. Isotonic eşik 0,83 olsaydı (yalnızca karşılaştırma):
2022 %41,7 / %2,7 · 2023 %38,7 / %3,1 · 2024 %39,2 / %4,1 · 2025 %37,2 / %4,6 (otomatik / hata).

Grafikler: `reports/v2/phase2/reliability_diagrams.png`, `risk_coverage.png`, `coverage_by_threshold.png`.

## Kalan sorunlar

- **Otomasyon ve sınıf adaleti arasında seçim gerekiyor.** Önceden tanımlı ölçüt temperature'ı seçti: güvenli
  (hata %2,0) ama şikâyetlerin yalnızca %11,6'sı otomatik. Isotonic otomasyonu üç katına çıkarıyor, ama borç tahsilatı
  ve bireysel kredi recall'unu düşürüyor.
- Bireysel kredi recall'u düzeltmeden sonra 0,446. Bu sınıf için hâlâ en zayıf halka ve daha fazla eğitim örneğine ihtiyaç var.
- Temkinli eşiğin güvencesi doğrulama ve testin aynı dağılımdan gelmesine dayanıyor; zaman kayması bunu zayıflatıyor.
