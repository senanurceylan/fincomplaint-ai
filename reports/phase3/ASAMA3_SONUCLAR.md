# Aşama 3: Sorun (Issue) kategorileri ve iki aşamalı sınıflandırmanın temeli

Veri v2 (`data/subset_v2.parquet`, 98.791 kayıt), eğitim 2017–2020, doğrulama 2021, test 2022–2025.
Komut: `python scripts/phase3_issue.py` (10 dk 9 sn). Ham çıktılar `phase3_results.json`, `issue_per_class_test.csv`.
Hiperparametre seçimi yapılmadı; ayarlar önceden sabitlendi. Test yalnızca ölçüldü.

## 1. Sorun etiketlerinin yıllar arasında uyumlaştırılması

CFPB sorun adlarını 2017 ve 2023'te değiştirdi. `src/fincomplaint/issues.py`:
- **Tüm ürünlerde:** 18 eski/yeni ad çifti tek ada toplandı. Örneğin "Problem with a credit reporting company's
  investigation…" (2017–2023) ile "Problem with a company's investigation…" (2023+) birleştirildi; 2017'deki
  "my/I" sürümleri "your/you" sürümleriyle birleştirildi.
- **Ürüne özel:** 2023'te ayrılan iki yeni sorun, 2023 öncesi alt sorunlarına bakılarak eski üst sorunlarına bağlandı.
  Taşıt kredisinde "Repossession" → "Struggling to pay your loan" (2017–2022'de geri alma alt sorunları buradaydı).
  Borç tahsilatında "Electronic communications" → "Communication tactics".
- **Kanıtı olmayan yeni sorunlar** (örneğin bireysel kredide "Issues with repayment", para transferinde "Trouble
  accessing funds in your mobile or digital wallet") birleştirilmedi; eğitimde görülmedikleri için "Diğer" oldu.

| | Ham | Uyumlaştırılmış |
|---|---|---|
| Farklı sorun adı | 151 | 132 |
| Ürün × sorun çifti | 208 | 183 |
| Testte eğitimde hiç görülmemiş sorun payı | **%8,0** | **%0,2** |

**Etiket uzayı:** Her ürün için eğitimde en az 30 örneği olan sorunlar ayrı sınıf, kalanlar "Diğer".
Ürün başına 5–16 sınıf, toplam 84 sorun sınıfı. "Diğer" payı testte %1,0. Bireysel kredide bu pay %30,7: az örnekli
ve 2023'te yeni sorunlar eklenen bir sınıf.

## 2. Sorun sınıflandırıcısı (ürün doğru verildiğinde)

Her ürün için ayrı TF-IDF + LR, yalnızca o ürünün eğitim kayıtlarıyla eğitildi.

| | Doğrulama 2021 | Test 2022–25 |
|---|---|---|
| Çoğunluk (ürünün en sık sorunu) | acc 0,473 · macro-F1 0,102 | acc 0,438 · macro-F1 0,101 |
| **Sorun modeli** | **acc 0,616 · macro-F1 0,464** | **acc 0,564 · macro-F1 0,421** |

Test yılları (acc / macro-F1): 2022 0,574 / 0,442 · 2023 0,575 / 0,420 · 2024 0,566 / 0,432 · 2025 0,543 / 0,414.

Ürün bazında (test):

| Ürün | Sınıf | Test | Accuracy | Macro-F1 | Çoğunluk acc |
|---|---|---|---|---|---|
| Öğrenci kredisi | 5 | 792 | 0,753 | 0,332 | 0,723 |
| Konut kredisi | 11 | 1.630 | 0,711 | 0,325 | 0,509 |
| Banka hesabı | 10 | 3.457 | 0,643 | 0,433 | 0,561 |
| Kredi kartı | 16 | 3.639 | 0,577 | 0,417 | 0,252 |
| Taşıt kredisi | 7 | 876 | 0,561 | 0,422 | 0,353 |
| Kredi raporu | 7 | 26.188 | 0,555 | 0,398 | 0,443 |
| Borç tahsilatı | 10 | 5.170 | 0,538 | 0,343 | 0,476 |
| Bireysel kredi | 9 | 563 | 0,460 | 0,319 | 0,252 |
| Para transferi | 9 | 1.619 | 0,408 | 0,255 | 0,300 |

## 3. İki aşamalı sistem ve düz model

İki aşamalı sistemde ürün, ana karar politikasından (v2 modeli + isotonic) geliyor; sorun, o ürünün modelinden.
"Ortak" doğruluk, ürün ve sorunun ikisinin de doğru olması.

| Test 2022–25 | Ürün acc | Ortak acc | Ortak macro-F1 |
|---|---|---|---|
| Çoğunluk (gerçek ürün verilerek, üst sınır gibi düşünülmemeli) | 1,000 | 0,438 | 0,075 |
| Düz model (tek sınıflandırıcı, "ürün \| sorun" etiketi) | 0,824 | 0,474 | 0,242 |
| **İki aşamalı** | **0,850** | **0,488** | **0,265** |

Test yılları (ortak acc / macro-F1):

| | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|
| İki aşamalı | 0,498 / 0,289 | 0,499 / 0,276 | 0,494 / 0,270 | 0,461 / 0,254 |
| Düz model | 0,495 / 0,271 | 0,485 / 0,261 | 0,470 / 0,244 | 0,444 / 0,232 |

- İki aşamalı sistem düz modelden her yıl daha iyi. Fark küçük ama tutarlı (ortak macro-F1 +0,02).
- Ürün doğru tahmin edildiğinde sorun %57,4 oranında doğru.
- Ana politikanın otomatik yönlendirdiği %39,2'lik kısımda ürün hatası %3,6, ama ortak doğruluk yalnızca %55,9.
  Ürün için güvenli olan otomasyon sorun için güvenli değil. Sorun aşaması kendi güven eşiğine ihtiyaç duyuyor.
- Eğitim süreleri: sorun modelleri 134 sn, düz model 386 sn.

## 4. Neden sorun sınıflandırması zor

- **Kredi raporu sorunları birbirine yakın:** "Incorrect information on your report", "Improper use of your report"
  ve "…investigation…" aynı şikâyet metninde sıkça birlikte geçiyor (tüketici hepsinden yakınıyor ama yalnızca birini seçiyor).
- **Dağılım kayması:** kredi raporunda "Improper use of your report" payı eğitimde %12, testte %30. Recall 0,37,
  precision 0,70: model bu sorunu eğitimdeki sıklığına göre az tahmin ediyor.
- Az örnekli sınıflar: bireysel kredide en büyük sınıf "Diğer"; "Can't contact lender or servicer" recall'u 0,14.

## Sonraki adımlar (henüz yapılmadı)

1. Sorun aşaması için ayrı kalibrasyon ve doğrulamadan seçilen güven eşiği: ürün ve sorun için ayrı AUTO_ROUTE kararı.
2. Kredi raporunda sorunların çok etiketli doğası: alt sorun (sub_issue) ve birden fazla sorunun metinde geçmesi.
3. Az örnekli ürünlerde sorun için daha fazla eğitim verisi: alt küme dışındaki 2017–2020 havuzu.
4. Daha güçlü metin temsili (ör. DistilBERT), aynı zaman bölmesiyle.
