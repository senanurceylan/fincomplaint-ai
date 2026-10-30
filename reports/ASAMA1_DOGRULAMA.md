# Aşama 1 doğrulaması

Çalıştırılan komut: `python scripts/validate_phase1.py` (ham çıktı: `reports/validation/phase1_validation.json`).
Betik kayıtlı model dosyasını yükleyip test metinlerini ham hâlinden yeniden tahmin eder; sonuçlar kayıtlı
`metrics.json` ile karşılaştırılır.

## 1. Benzersiz kayıt sayısı

Tekrar temizliği alt küme seçilmeden **önce**, 2017–2025 arasındaki tüm metinli havuzda yapıldı:
3.597.532 kayıttan 1.422.747 tekrar çıkarıldı, 2.168.180 benzersiz kayıt kaldı. 99.000'lik alt küme bu havuzdan çekildi.
Bu yüzden alt kümede tekrar yok:

| | Sayı |
|---|---|
| Alt küme satırı | 99.000 |
| Benzersiz Complaint ID | 99.000 |
| Benzersiz temizlenmiş metin | 99.000 |
| Benzersiz ham metin | 99.000 |

## 2. Kümeler

| Sınıf | Eğitim (2017–2020) | Doğrulama (2021) | Test (2022–2025) |
|---|---|---|---|
| Kredi raporu | 17.380 | 5.009 | 26.246 |
| Borç tahsilatı | 9.054 | 2.095 | 5.170 |
| Kredi kartı | 4.750 | 1.066 | 3.639 |
| Konut kredisi | 4.319 | 929 | 1.630 |
| Banka hesabı | 3.010 | 803 | 3.457 |
| Öğrenci kredisi | 2.088 | 131 | 792 |
| Para transferi | 1.218 | 525 | 1.633 |
| Taşıt kredisi | 1.151 | 272 | 876 |
| Bireysel kredi | 1.030 | 170 | 557 |
| **Toplam** | **44.000** | **11.000** | **44.000** |

## 3–4. Model ve hedef

- Accuracy 0,842 / macro-F1 0,739: **zaman bölmesiyle** eğitilen model (eğitim 2017–2020, test 2022–2025), `reports/baseline/model.joblib`.
- Model: `TfidfVectorizer(ngram_range=(1,2), min_df=3, max_features=200000, sublinear_tf=True)` → `LogisticRegression(C=4, class_weight="balanced", solver="lbfgs", max_iter=2000)`.
- Ön işleme (`prepare.clean_text`): CFPB'nin XXXX maskeleri silinir, `{$123.00}` tutarları "PARA" yapılır, boşluklar sadeleşir, küçük harfe çevrilir.
- Hedef: **ürün** (CFPB `Product` alanı). CFPB'nin 2017 ve 2023'te değiştirdiği ürün adları **9 sınıfa** birleştirildi. **Sorun (Issue) alanı henüz sınıflandırılmıyor.**
- Doğrulama yılı (2021) yalnızca güven eşiği seçimi için kullanıldı; modelin eğitimine girmedi.
- Kayıtlı modelle yeniden hesaplanan test sonucu: accuracy 0,842068, macro-F1 0,739034. Kayıtlı değerlerle birebir aynı.

## 5. Test yılı başına sonuçlar

| Yıl | Kayıt | Accuracy | Macro-F1 |
|---|---|---|---|
| 2022 | 11.000 | 0,846 | 0,731 |
| 2023 | 11.000 | 0,844 | 0,739 |
| 2024 | 11.000 | 0,846 | 0,735 |
| 2025 | 11.000 | 0,833 | 0,736 |

Dört yılın hepsinde 9 sınıf da bulunuyor. Eğitimden 5 yıl sonra (2025) accuracy yaklaşık 1,3 puan düşüyor; macro-F1 yatay.

## 6. Kümeler arası tekrar

| Çift | Ortak Complaint ID | Ortak temiz metin | Ortak ham metin |
|---|---|---|---|
| Eğitim–Doğrulama | 0 | 0 | 0 |
| Eğitim–Test | 0 | 0 | 0 |
| Doğrulama–Test | 0 | 0 | 0 |

Birebir olmayan ama çok benzer metinler (TF-IDF kosinüs ≥ 0,9): doğrulamada 167, testte 104 kayıt (eğitim betiği çıktısı).

## 7. Kaydet → yükle → tahmin

Model `joblib` ile kaydedilip `fincomplaint.inference.load_model` ile yüklendi; `inference.predict` ham metne
eğitimdekiyle aynı `clean_text` adımını uygulayıp tahmin yapıyor. 44.000 test kaydında yeniden yüklenen modelin
tahminleri **birebir aynı**, güven değerlerindeki en büyük fark 0,0. Ayrıca `tests/test_pipeline.py::test_model_roundtrip` aynı şeyi küçük veriyle sınıyor.

## 8. Yeniden üretilebilirlik ve testler

Tohumlar, veri sürümü, SHA256 değerleri ve paket sürümleri: [DATA.md](../DATA.md#yeniden-üretilebilirlik), `requirements-lock.txt`.
Alt küme aynı tohumla (42) sıfırdan yeniden üretildi: 99.000 satır, aynı Complaint ID'ler aynı sırada, `DataFrame.equals` doğru ve iki dosyanın SHA256 değeri birebir aynı (`b65b750e…50ca`). Model eğitimi yeniden çalıştırılmadı; kayıtlı model dosyasıyla test sonuçları birebir yeniden hesaplandı (madde 3).

Testler: `python -m pytest -q` → **5 passed** (yapay veriyle duman testleri; gerçek sonuç üretmez).

## Çalıştırılan komutlar

```bash
python scripts/fetch_archive.py         # (ilk turda curl ile aynı 21 URL indirildi)
python scripts/build_dataset.py         # 3 dk
python scripts/make_subset.py           # 5 dk
python scripts/check_label_changes.py
python scripts/train_baseline.py        # 9,5 dk (iki model + sızıntı kontrolü)
python scripts/validate_phase1.py       # 1 dk
python scripts/make_subset.py --out data/subset_rerun.parquet --report data/rerun_profile
python -m pytest -q
```
