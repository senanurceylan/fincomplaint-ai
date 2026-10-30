# Aşama 1 sonuçları: CFPB verisi ve ilk model

Tüm rakamlar 30 Ekim 2026'da gerçek CFPB verisiyle bu depodaki betiklerle üretildi.
Ham çıktılar: `reports/data_profile/*.json`, `reports/baseline/metrics.json`, `reports/baseline_train.log`.

## 1. Veri erişimi

Resmî FOIA metin arşivi (21 zip) ve güncel tam döküm doğrudan CFPB sunucusundan indirildi. Ayrıntı: [DATA.md](../DATA.md).

## 2–3. Alanlar ve örnekler

Metin, ürün, sorun ve tarih alanları arşivde birlikte bulunuyor. 15 gerçek kayıt: [data_profile/examples.md](data_profile/examples.md).

Arşivin tamamında eksik oranları (17,5 milyon kayıt): metin %78,0, alt sorun %5,3, alt ürün %1,3, eyalet %0,4;
tarih, ürün, sorun, şirket ve Complaint ID'de eksik yok.

## 4–5. Alt küme, tekrarlar ve sınıf dağılımı

| Adım | Kayıt |
|---|---|
| Metinli kayıt (tümü) | 3.851.415 |
| 2017–2025 arası | 3.597.532 |
| Eşlenemeyen ürün atıldı ("Debt or credit management" 4.505, "Other financial service" 66) | |
| 20 karakterden kısa metin atıldı | 2.034 |
| Birebir aynı (temizlenmiş) metin, en erkeni tutuldu | −1.422.747 |
| Tekrarsız havuz | 2.168.180 |
| **Alt küme: her yıldan 11.000 rastgele kayıt** | **99.000** |

Tekrarlar: metinlerin **%39,6'sı** başka bir şikâyetle birebir aynı (260.589 grup). 2.972 grupta aynı metin farklı ürün
etiketi almış, 7.834 grup birden çok yıla yayılıyor. Temizlenmeseydi aynı metin hem eğitimde hem testte olabilirdi.

Alt kümedeki sınıf dağılımı: Kredi raporu %49,1 · Borç tahsilatı %16,5 · Kredi kartı %9,6 · Banka hesabı %7,3 ·
Konut kredisi %7,0 · Para transferi %3,4 · Öğrenci kredisi %3,0 · Taşıt kredisi %2,3 · Bireysel kredi %1,8.
Alt kümede eksik: alt sorun %12,7, alt ürün %0,9; metin, ürün, sorun, tarih eksiksiz. Metin uzunluğu medyan 140 kelime.

## 6. Tarihe göre ayrım

| Küme | Tarih | Kayıt | Kredi raporu payı |
|---|---|---|---|
| Eğitim | 2017-01-01 – 2020-12-31 | 44.000 | %39,5 |
| Doğrulama | 2021-01-01 – 2021-12-31 | 11.000 | %45,5 |
| Test | 2022-01-01 – 2025-12-31 | 44.000 | %59,7 |

Sınıf dağılımı zamanla belirgin biçimde kayıyor (kredi raporu payı artıyor, konut kredisi %9,8'den %3,7'ye düşüyor).

## 7–8. TF-IDF + Lojistik Regresyon

TF-IDF (1-2 gram, en fazla 200 bin özellik) + Lojistik Regresyon (C=4, sınıf ağırlığı dengeli). Eğitim ~5 dk, 4 çekirdek.

| Bölme | Accuracy | Macro-F1 | ECE | Hata ≤ %5 hedefinde otomatik yönlendirilen |
|---|---|---|---|---|
| Zaman (2017–20 → 2022–25) | **0,842** | **0,739** | 0,065 | %23,4 (gerçekleşen hata %3,0) |
| Rastgele (aynı boyutlar) | 0,826 | 0,758 | 0,051 | %46,0 (gerçekleşen hata %5,2) |

Test yıllarına göre accuracy (zaman bölmesi): 2022 0,846 · 2023 0,844 · 2024 0,846 · 2025 0,833.

Sınıf bazlı (zaman bölmesi, test):

| Sınıf | Precision | Recall | F1 | Destek |
|---|---|---|---|---|
| Kredi raporu | 0,928 | 0,903 | 0,915 | 26.246 |
| Konut kredisi | 0,835 | 0,891 | 0,862 | 1.630 |
| Öğrenci kredisi | 0,741 | 0,860 | 0,796 | 792 |
| Banka hesabı | 0,787 | 0,788 | 0,788 | 3.457 |
| Kredi kartı | 0,721 | 0,745 | 0,733 | 3.639 |
| Para transferi | 0,725 | 0,724 | 0,724 | 1.633 |
| Borç tahsilatı | 0,682 | 0,728 | 0,704 | 5.170 |
| Taşıt kredisi | 0,639 | 0,653 | 0,646 | 876 |
| Bireysel kredi | 0,496 | 0,470 | 0,483 | 557 |

Yorum: Zaman bölmesinde accuracy daha yüksek çünkü test kümesinde en kolay sınıf (kredi raporu) daha fazla;
macro-F1 ve kapsam ise rastgele bölmede daha iyi. Yani rastgele bölme az görülen sınıflarda ve güven eşiğinde iyimser.
En zayıf sınıflar bireysel kredi ve taşıt kredisi; bunlar en az örneği olan sınıflar.

## 9. Sızıntı ve etiket değişimi

- Eğitim ile doğrulama/test arasında ortak Complaint ID: 0 / 0
- Birebir aynı temiz metin: 0 / 0
- Eğitimdeki bir metne kosinüs benzerliği ≥ 0,9 olan (neredeyse aynı) kayıt: doğrulamada 167 (%1,5), testte 104 (%0,2). Medyan en yüksek benzerlik 0,16.
- Tarih sırası: eğitim < doğrulama < test, çakışma yok.
- Etiket değişimi: alt kümedeki 99.000 şikâyetin tamamı güncel dökümde (30 Ekim 2026) bulundu; ürün, alt ürün, sorun, alt sorun alanlarının **hiçbiri** arşivdekinden farklı değil. Bu yalnızca 14 Eylül – 30 Ekim 2026 arasını kapsar; yayından önceki yeniden sınıflandırmalar görülemez.
- Taksonomi değişimleri (CFPB ürün adlarını Nisan 2017 ve 2023'te değiştirdi) `prepare.PRODUCT_MAP` ile tek sınıfa birleştirildi.

## Bilinen sınırlar

- Bireysel kredi ve taşıt kredisi sınıflarında F1 0,65'in altında.
- Kalibrasyon zaman kaymasıyla bozuluyor (ECE 0,051 → 0,065), bu yüzden hata ≤ %5 hedefinde otomatik kapsam %46'dan %23'e düşüyor.
- Sorun (Issue) alanı henüz modellenmedi.
