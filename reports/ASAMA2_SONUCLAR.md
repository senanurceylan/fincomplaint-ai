# Aşama 2: Güvenilir tahmin ve uzman inceleme

Tüm rakamlar 30 Ekim 2026'da gerçek CFPB alt kümesiyle (`data/subset.parquet`, SHA256 `b65b750e…50ca`) üretildi.
Komut: `python scripts/phase2_calibration.py` (≈2 dk). Ham çıktılar `reports/phase2/` altında.

## Kurulum ve kurallar

- **Model:** Aşama 1'in zaman bölmesi modeli (TF-IDF + Lojistik Regresyon, eğitim 2017–2020), değiştirilmeden donduruldu.
- **Kalibrasyon ve eşik yalnızca doğrulama yılında (2021, 11.000 kayıt) öğrenildi.** Doğrulama içinde 5 katlı
  çapraz (out-of-fold, OOF) olasılıklar kullanıldı: her kaydın olasılığı, o kaydı görmemiş bir kalibratörden geliyor.
- **Seçim kuralları deneyden önce koda yazıldı:** yöntem = en düşük doğrulama Brier skoru; eşik = otomatik kısımda hata ≤ %5.
- **Test (2022–2025, 44.000 kayıt) hiçbir seçimde kullanılmadı**, yalnızca ölçüldü.
- Tohum: 42 (katlama). Karar modülü: `src/fincomplaint/decision.py`.

## 1–3. Kalibrasyon yöntemleri

| Yöntem | Doğr. Brier | Doğr. NLL | Doğr. ECE | Test Brier | Test ECE | Test accuracy | Test macro-F1 |
|---|---|---|---|---|---|---|---|
| Yok | 0,3058 | 0,628 | 0,053 | 0,2544 | 0,065 | 0,842 | 0,739 |
| Sigmoid (Platt, sınıf başına) | 0,3011 | **0,606** | 0,104 | 0,2556 | 0,124 | 0,846 | 0,730 |
| **Isotonic (seçilen)** | **0,3005** | 0,613 | 0,083 | 0,2533 | 0,105 | **0,849** | 0,736 |
| Temperature | 0,3038 | 0,624 | **0,048** | **0,2497** | **0,050** | 0,842 | 0,739 |

![Güvenilirlik diyagramı](phase2/reliability_diagrams.png)

Önceden belirlenen kurala göre (en düşük doğrulama Brier skoru) **isotonic** seçildi. Ancak fark çok küçük
(0,3005 ve 0,3038). Isotonic ve sigmoid, sınıfları ayrı ayrı kalibre edip sonra normalize ettiği için tahmin edilen
sınıfı da değiştiriyor. Accuracy biraz artıyor ama az örnekli sınıfların recall'u düşüyor (bkz. madde 8).
Bu yöntemlerin en yüksek sınıf olasılığı gerçek doğruluğun altında kalıyor (diyagramda çizgiler köşegenin üstünde, yani
model olduğundan az emin görünüyor). En iyi kalibre olan yöntem temperature (test ECE 0,050), ama tahminleri hiç değiştirmiyor.
Kalibrasyonsuz model de olduğundan az emin.

## 4. Eşik (yalnızca doğrulama)

| Eşik kuralı | Eşik | Açıklama |
|---|---|---|
| Deneysel | 0,788 | Doğrulama OOF'ta otomatik kısmın hatası tam %5 olan en düşük eşik |
| **Temkinli (karar modülünde kullanılan)** | **0,83** | Hatanın %95 üst güven sınırı (Clopper-Pearson, 99 eşik için Bonferroni düzeltmeli) ≤ %5 olan en düşük eşik |

## 5. Eşiğe göre sonuçlar (isotonic)

| Eşik | Doğr. kapsam | Doğr. hata | Doğr. seç. macro-F1 | Test kapsam | Test seç. accuracy | Test hata | Test seç. macro-F1 |
|---|---|---|---|---|---|---|---|
| 0,50 | 0,908 | 0,157 | 0,779 | 0,924 | 0,881 | 0,120 | 0,785 |
| 0,60 | 0,730 | 0,111 | 0,825 | 0,787 | 0,919 | 0,081 | 0,820 |
| 0,70 | 0,572 | 0,083 | 0,863 | 0,645 | 0,944 | 0,056 | 0,846 |
| 0,80 | 0,397 | 0,048 | 0,890 | 0,440 | 0,960 | 0,040 | 0,865 |
| 0,85 | 0,300 | 0,030 | 0,915 | 0,334 | 0,969 | 0,031 | 0,873 |
| 0,90 | 0,185 | 0,020 | 0,959 | 0,186 | 0,977 | 0,023 | 0,866 |
| 0,95 | 0,031 | 0,006 | 0,979 | 0,023 | 0,996 | 0,004 | 0,992 |
| deneysel 0,788 | 0,415 | 0,050 | 0,891 | 0,464 | 0,957 | 0,043 | 0,858 |
| **temkinli 0,83** | **0,338** | **0,036** | **0,915** | **0,376** | **0,965** | **0,035** | **0,869** |

Tam tablo: `phase2/threshold_table.csv`. Kapsam = otomatik yönlendirilen pay; hata = otomatik kısımdaki yanlış oranı.

![Risk-kapsam eğrisi](phase2/risk_coverage.png)
![Eşiğe göre kapsam](phase2/coverage_by_threshold.png)

## 6. Karar modülü

`DecisionPolicy.decide(metinler)` ham metni temizler, kalibre olasılıkları hesaplar ve her şikâyet için
`label`, `confidence` ve `decision` (`AUTO_ROUTE` / `HUMAN_REVIEW`) döndürür. Testte (temkinli eşik 0,83):
**16.531 AUTO_ROUTE, 27.469 HUMAN_REVIEW**. Politika dosyası `phase2/decision_policy.joblib` (GitHub'a gitmez),
ayarları `phase2/decision_policy.json`.

## 7. Test yıllarına göre (temkinli eşik 0,83)

| Yıl | Kayıt | Kapsam | Seçici accuracy | Hata | Seçici macro-F1 | ECE (isotonic) |
|---|---|---|---|---|---|---|
| 2022 | 11.000 | 0,400 | 0,974 | 0,026 | 0,888 | 0,108 |
| 2023 | 11.000 | 0,371 | 0,968 | 0,032 | 0,877 | 0,110 |
| 2024 | 11.000 | 0,375 | 0,962 | 0,038 | 0,870 | 0,108 |
| 2025 | 11.000 | 0,356 | 0,956 | 0,044 | 0,840 | 0,096 |

Deneysel eşikte (0,788) 2025 hatası **%5,2** ile hedefi aşıyor (2022 %3,5 · 2023 %3,9 · 2024 %4,5).
Temkinli eşik dört yılın hepsinde %5'in altında kaldı, ama hata her yıl artıyor (%2,6 → %4,4). Zaman kayması
eşiğin güvence payını yiyor, bu yüzden eşiğin periyodik olarak yeniden seçilmesi gerekecek.

## 8. Bireysel kredi ve taşıt kredisi

Sınıf bazlı karar sonuçları (test, isotonic, eşik 0,83):

| Sınıf | Test | Recall (tümü) | Precision (tümü) | Otomatiğe giden payı | Otomatik precision |
|---|---|---|---|---|---|
| Bireysel kredi | 557 | 0,388 | 0,607 | 0,092 | 0,952 (21 kayıt) |
| Taşıt kredisi | 876 | 0,612 | 0,715 | 0,111 | 0,939 (66 kayıt) |
| Kredi raporu (karş.) | 26.246 | 0,947 | 0,896 | 0,475 | 0,969 |

Bulgular:

1. **Karar modülü bu sınıfları büyük ölçüde uzmana gönderiyor:** bireysel kredinin %91'i, taşıt kredisinin %89'u HUMAN_REVIEW.
   Otomatiğe gidenlerde precision %94–95. Yani zayıf sınıflar otomatik hatayı büyütmüyor, uzman yükünü büyütüyor.
2. **En büyük karışma "Kredi raporu" ile:** bireysel kredinin 119, taşıt kredisinin 190 hatası kredi raporuna gidiyor.
   Hatalı kayıtların sorun alanlarında "Incorrect information on your report" gibi rapor konuları var: tüketici
   bir kredinin rapora yansımasından şikâyet ediyor, ürünü ise kredi olarak seçiyor. Metin tek başına bu ayrımı zor yapıyor.
3. **Bireysel kredi ↔ taşıt kredisi karışması:** 33 taşıt kredisi bireysel krediye, 27 bireysel kredi taşıt kredisine kaçıyor.
   "Title loan" (araç ruhsatı karşılığı kredi) CFPB'de bireysel kredi altında ama metni araçtan söz ediyor.
4. **Etiket eşleme hatası bulundu:** 2017'deki eski "Consumer Loan" ürünü `PRODUCT_MAP`'te bireysel krediye eşleniyor.
   Ama alt ürünlerinin 104'ü **"Vehicle loan" (92) ve "Vehicle lease" (12)**, yani gerçekte taşıt kredisi.
   Bireysel kredinin eğitim örneklerinin ~%10'u bu yüzden yanlış etiketli. Bu, Aşama 1 etiketlerini etkileyen gerçek bir hata.
   Düzeltilmesi modeli yeniden eğitmeyi gerektirdiği için bu aşamada değiştirilmedi.
5. **Isotonic bireysel kredi recall'unu düşürüyor:** kalibrasyonsuz modelde 0,470 iken isotonic sonrası 0,388.
6. **Alt ürün kayması:** bireysel kredide "Installment loan" payı eğitimde %43, testte %52; "Payday loan" %24'ten %18'e düşüyor.
   Recall alt ürüne göre: installment 0,34 · personal line of credit 0,38 · title 0,44 · payday 0,52.

## 9. Testler ve CI

- `python -m pytest -q` → **15 passed** (Aşama 1'in 5 testi + 10 yeni test). Yeni testler: Brier/NLL sınırları,
  güvenilirlik aralıkları, temkinli eşiğin deneyselden yüksek ve hedefi tutması, 4 kalibratörün sınıf sırasını koruması,
  karar modülünün eşiğe göre yönlendirmesi, kaydet/yükle sonrası aynı karar.
- GitHub Actions: `.github/workflows/tests.yml` (Python 3.13, her push ve PR'da pytest). Testler yapay veri kullanıyor, CFPB verisi gerektirmiyor.

## 10. Sıfırdan yeniden eğitim

Komut: `python scripts/train_baseline.py --out reports/baseline_rerun` (aynı alt küme, aynı kod; süre 11 dk 1 sn,
4 çekirdek, diğer deneylerle paralel çalışırken).

| Karşılaştırma (ilk eğitim ↔ yeniden eğitim) | Sonuç |
|---|---|
| Zaman bölmesi accuracy / macro-F1 / ECE | 0,842068 / 0,739034 / 0,064999, birebir aynı |
| Rastgele bölme accuracy / macro-F1 / ECE | 0,826432 / 0,758435 / 0,051072, birebir aynı |
| TF-IDF sözlüğü | aynı |
| LR katsayılarındaki en büyük fark | 0,0 |
| 44.000 test tahmini / olasılıklardaki en büyük fark | %100 aynı / 0,0 |
| `model.joblib` SHA256 | iki dosyada da `17b74268…c87e` |

Alt kümenin sıfırdan yeniden üretimi de Aşama 1 doğrulamasında birebir aynı çıkmıştı. Yeniden indirme (1,4 GB) bu
aşamada tekrarlanmadı; zip'lerin SHA256 değerleri `DATA.md`'de.

## Kalan sorunlar

- "Consumer Loan → Vehicle loan/lease" etiket eşleme hatası düzeltilip model yeniden eğitilmeli (Aşama 1 sonuçları değişecek).
- Seçim kuralı isotonic'i seçti, ama temperature hem daha iyi kalibre hem az örnekli sınıflara daha adil. Bu ikisi arasındaki tercih
  bir tasarım kararı; doğrulamada aynı hata hedefinde temperature kapsamı %22,6, isotonic %41,5.
- Temkinli eşiğin güvencesi doğrulama ile test aynı dağılımdan gelirse geçerli; zaman kayması nedeniyle 2025'te pay daralıyor.
- Sınıf başına eşik ve "kredi raporu mu, kredi mi" ayrımı için sorun (Issue) bilgisi henüz kullanılmıyor.
