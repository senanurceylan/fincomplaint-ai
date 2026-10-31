# Aşama 4: Uçtan uca iki aşamalı karar (ürün + sorun birlikte)

Komutlar: `python scripts/build_valid2021.py`, `python scripts/check_issue_mapping.py`,
`python scripts/phase4_joint_decision.py` (12 dk). Ham çıktılar bu klasörde (`phase4_results.json`, `*.csv`).
Eğitim 2017–2020 alt kümesi (43.893), test 2022–2025 alt kümesi (43.934). İkisi de Aşama 1–3 ile aynı.
Test hiçbir seçimde kullanılmadı.

## Özet

**%5 ortak hata hedefi 2021 doğrulamasında hiçbir yöntemle sağlanamadı.** Bu nedenle seçilen politika şu:
**tüm şikâyetler HUMAN_REVIEW** (otomasyon %0, uzman yükü %100).

Eşikleri gevşetmedim. En emin olunan kayıtlarda bile ürün + sorun çiftinin hatası %10'un altına inmiyor.
Bu hataların %85'i ürünü doğru, sorunu yanlış olan kayıtlar. Asıl darboğaz sorun sınıflandırması: özellikle kredi
raporundaki iç içe geçen sorun kategorileri.

Ürün güvenine dayalı eski politika (Aşama 2–3) testte kayıtların %39,2'sini otomatik yönlendiriyordu. Ürün + sorun
çifti olarak bakıldığında bu kayıtların **%44,1'inde** en az biri yanlış. Ürün hatası ise %3,6.

## 1. Genişletilmiş doğrulama verisi

Ayrıntı: [DATA.md](../../DATA.md#genişletilmiş-doğrulama-verisi-val2021_full-aşama-4) ve `valid2021_manifest.json`.

| | Kayıt |
|---|---|
| Arşivde 2021 metinli kayıt | 203.570 |
| Tekrar temizliği sonrası | 164.158 |
| Eğitim/testle çakışma nedeniyle çıkarılan | 71 |
| **val2021_full** | **164.087** |
| VAL-A (kalibratörler) / VAL-B (eşik seçimi) | 82.043 / 82.044 |

Çakışma dört ölçütle kontrol edildi: Complaint ID, ham metin SHA256, temiz metin SHA256 ve yalnızca harf/rakam
bırakılmış metin SHA256. İlk üç ölçütte çakışma 0. Dördüncü ölçütte eğitimle 35, testle 36 kayıt çakıştı ve
bunların hepsi çıkarıldı. Kalan kümede dört ölçütün hiçbirinde çakışma yok (betikte `assert` ile doğrulanıyor).

Alanlar: ürün, alt ürün, sorun ve metin %0 eksik, alt sorun %14,9 eksik. Sınıf dağılımı eski 11 bin kayıtlık 2021
örneklemiyle neredeyse aynı; en büyük fark 0,23 puan. Sorun etiket uzayı yalnızca eğitim verisinden kuruldu (84 sınıf).
"Diğer" payı doğrulamada %0,9, testte %1,0.

## 2. Sorun adı eşlemelerinin kontrolü

`issue_mapping_check.csv`: her eşleme için iki adın ilk ve son kullanım tarihi, alt ürünleri, alt sorun örtüşmesi ve
örnek Complaint ID'ler. Metin alıntıları yalnızca yerel dosyada tutuluyor (`mapping_examples_local.md`, GitHub'a gitmez).

| Tür | Sayı | Kanıt | Varsayım |
|---|---|---|---|
| Ardışık ad değişikliği | 13 | Eski ad en geç 22 Nisan 2017'de bırakılmış, yeni ad 24 Nisan 2017'de başlamış (soruşturma adında 24 Ağustos 2023 → 25 Ağustos 2023) | CFPB formu yeniden adlandırdı, kavram aynı |
| Eşzamanlı ad | 5 | İki ad aynı dönemde, farklı alt ürün formlarında kullanılıyor. Örnek: "Trouble using the card" ön ödemeli kartlarda, "Trouble using your card" kredi kartlarında | Aynı kavramın farklı form sürümleri |
| Ürüne özel yeniden bağlama | 2 | 2023'te ayrılan yeni sorunun kayıtlarının %38'i (taşıt kredisi) ve %35'i (borç tahsilatı), 2023 öncesinde ana sorunun altında görülen alt sorunlara sahip | Kısmi kanıt; zayıf varsayım olarak işaretlendi |

2017'deki eski adların çoğunda alt sorun sütunu boş ya da farklı adlandırılmış. Bu yüzden alt sorun örtüşmesi 0
çıkıyor. Bu eşleşmeler için kanıt, tarihlerin ardışık olması ve aynı alt ürünlerde kullanılmaları.
"Cont'd attempts collect debt not owed" adının alt sorunlarının %27'si yeni adın altında da birebir geçiyor
("Debt is not mine", "Debt was paid").

## 3. Yöntemler

Bütün kalibratörler VAL-A'da, bütün eşikler VAL-B'de öğrenildi. Hedef: otomatik yönlendirilen çiftlerde ortak hata
(ürün ya da sorun yanlış) için %95 tek yönlü Clopper-Pearson üst sınırı %5'i geçmemeli. Bonferroni düzeltmesi
yöntem ızgarasındaki tüm eşiklere uygulandı. Her eşikte en az 30 otomatik kayıt şartı arandı.

| Yöntem | Tahmin | Güven | Izgara |
|---|---|---|---|
| A0 eski politika | ürün → sorun (kademeli) | 2021 alt kümesinde kalibre ürün, eşik 0,83 (ürün hatası için seçilmişti) | — |
| A yalnız ürün | kademeli | isotonic ürün güveni (VAL-A) | 199 |
| B iki eşik | kademeli | ürün ≥ t₁ ve sorun ≥ t₂. Sorun güveni, her ürünün modeli için gerçek ürün verilerek isotonic kalibre edildi | 50 × 50 |
| C1 ortak çarpım | en yüksek P(ürün)·P(sorun\|ürün) çifti | çift skoru, ortak doğrulukla isotonic | 2 × 199 |
| C2 ortak meta-model | C1 ile aynı çift | 17 güven özelliğinden (çift skoru, paylar, ürün entropisi, ürün) lojistik regresyon + isotonic | 2 × 199 |
| C sınıf | C2 | tahmin edilen ürün başına ayrı eşik | 9 × 199 |
| D hepsi uzmana | — | — | — |

C yöntemleri ürün belirsizliğini doğrudan hesaba katıyor. Bir çiftin skoru, ürün olasılığı ile sorun olasılığının
çarpımı. Ürün yanlışsa o çiftin sorunu da yanlış sayılıyor. Ortak çözümleme testte ürün tahminini kayıtların %5,9'unda
değiştirdi.

## 4. Sonuçlar (hedef %5)

### Eşik seçimi (VAL-B, 82.044 kayıt)

| Yöntem | Seçilen eşik | Otomatik | Not |
|---|---|---|---|
| A, B, C1, C2, C sınıf | yok | %0 | Hiçbir eşikte üst sınır ≤ %5 değil |
| D | — | %0 | — |

VAL-B'de en emin olunan kayıtlarda gözlenen ortak hata:

| Yöntem | En emin 30 | En emin 100 | En emin 1.000 | En emin %5 (4.102) |
|---|---|---|---|---|
| A ürün güveni | %46,7 | %41,0 | %36,7 | %36,4 |
| B güveni (ürün × sorun) | %23,3 | %15,0 | %12,1 | %14,8 |
| C1 | %26,7 | %12,0 | %15,2 | %18,5 |
| C2 | **%10,0** | %12,0 | **%11,4** | **%13,8** |

En emin %5'teki 567 hatanın 87'sinde ürün yanlış, 480'inde ürün doğru ama sorun yanlış. En sık karışmalar:

| Ürün | Gerçek sorun | Tahmin | Sayı |
|---|---|---|---|
| Kredi raporu | Incorrect information on your report | Improper use of your report | 97 |
| Kredi raporu | Problem with a company's investigation… | Improper use of your report | 37 |
| Kredi raporu | Incorrect information on your report | Problem with a company's investigation… | 35 |
| Borç tahsilatı | Attempts to collect debt not owed | Communication tactics | 33 |
| Konut kredisi | Closing on a mortgage | Applying for a mortgage or refinancing… | 21 |
| Konut kredisi | Trouble during payment process | Struggling to pay mortgage | 21 |

### Test 2022–2025 (seçilen politikalarla)

A, B, C1, C2 ve C sınıf politikalarında güvence verilemedi. Bu yüzden testte hepsi D ile aynı: %0 otomatik, uzman
yükü 2022'de 10.963, 2023'te 10.971, 2024'te 11.000, 2025'te 11.000 kayıt (toplam 43.934).
Tahminlerin kendisi (uzmana öneri olarak gösterilecek değerler):

| Test | 2022 | 2023 | 2024 | 2025 | Tümü |
|---|---|---|---|---|---|
| Kademeli: ortak macro-F1 | 0,289 | 0,278 | 0,270 | 0,248 | 0,264 |
| Ortak çözümleme: ortak macro-F1 | 0,287 | 0,269 | 0,264 | 0,247 | 0,261 |
| Kademeli: ortak doğruluk | 0,498 | 0,500 | 0,495 | 0,460 | 0,488 |
| **A0 eski politika: otomatik / ortak hata** | %41,7 / %44,6 | %38,7 / %42,1 | %39,2 / %43,8 | %37,2 / %45,7 | %39,2 / %44,1 |
| A0: aynı kayıtlarda yalnız ürün hatası | %2,7 | %3,1 | %4,1 | %4,6 | %3,6 |

Ortak çözümleme (C) ortak doğruluğu artırmadı (0,4874 ve 0,4879). Ürün doğruluğunu ise 0,850'den 0,840'a düşürdü.
C yöntemlerinin katkısı tahminde değil, güvenin ne kadar doğru ölçüldüğünde.

### Kalibrasyon (güven ile ürün + sorun doğruluğu arasındaki ECE, 15 aralık)

| Güven | VAL-B | Test | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|
| A ürün güveni | 0,217 | 0,256 | 0,251 | 0,244 | 0,253 | 0,275 |
| B ürün × sorun (bağımsızlık varsayımı) | 0,055 | 0,033 | 0,045 | 0,048 | 0,032 | 0,023 |
| C1 | 0,008 | 0,045 | 0,038 | 0,030 | 0,052 | 0,082 |
| **C2** | **0,006** | **0,024** | 0,017 | 0,015 | 0,029 | 0,060 |

Ürün güveni ortak doğruluk için ciddi biçimde aşırı iyimser: ortalama güven 0,74, ortak doğruluk 0,49.
C2 en iyi kalibre edilen güven, ama 2025'te kayma büyüyor (ECE 0,060). Testte Brier skorları: A 0,309, B 0,223,
C1 0,232, C2 0,221.

## 5. Duyarlılık analizi (ana karar değil)

Hedef %5 yerine daha yüksek olsaydı ne olurdu? Eşikler yine yalnızca VAL-B'de seçildi. Bu tablo hedefi gevşetme
önerisi değil; yöntemleri birbiriyle karşılaştırmak için. Tam tablo: `sensitivity_targets.csv`.

| Hedef | Yöntem | VAL-B otomatik | Test otomatik | Test hata | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|---|
| %10 | hepsi | %0 | %0 | — | | | | |
| %15 | B | %2,0 | %1,3 | %12,4 | %10,1 | %16,3 | %10,3 | %11,7 |
| %15 | C sınıf (yalnız konut kredisi) | %2,9 | %1,2 | %11,9 | %11,8 | %16,6 | %8,8 | %7,9 |
| %20 | B | %13,4 | %12,0 | %22,9 | %18,5 | %20,0 | %22,7 | **%29,0** |
| %20 | C2 | %12,5 | %10,6 | %21,4 | %18,0 | %18,3 | %20,9 | **%27,9** |
| %25 | C2 | %19,5 | %18,7 | %25,0 | %20,9 | %22,1 | %25,3 | **%30,6** |
| %25 | B | %21,1 | %18,5 | %26,1 | %21,7 | %22,7 | %26,4 | **%32,4** |
| her hedef | A | %0 | %0 | — | | | | |

Gözlemler:
- **A hiçbir hedefte (en gevşeği %30) otomasyon üretemiyor.** Ürün güveni, sorunun doğru olup olmadığını ayırt etmiyor.
- C2 ve B benzer. C2, %25 ve %30 hedeflerinde daha yüksek otomasyonla aynı ya da daha düşük hatayı veriyor.
- Hedef 2022–2023'te tutuyor, 2024–2025'te aşılıyor. Kayma, Aşama 2'deki ürün kaymasından daha büyük.

## 6. Az örnekli sınıflar

`per_class_most_confident.csv`: her ürün için, o ürün olarak tahmin edilen en emin 30/100/300/1.000 kaydın ortak hatası.

| Ürün (VAL-B'de tahmin edilen) | Kayıt | En emin 100: hata (üst sınır) | En emin 300 | En emin 1.000 |
|---|---|---|---|---|
| Konut kredisi | 7.425 | %8,0 (%14,0) | %8,0 (%11,1) | %8,6 (%10,2) |
| Öğrenci kredisi | 1.048 | %7,0 (%12,8) | %12,3 | %38,7 |
| Kredi kartı | 6.617 | %10,0 (%16,4) | %10,7 | %14,5 |
| Kredi raporu | 43.406 | %18,0 (%25,5) | %15,7 | %14,8 |
| Borç tahsilatı | 10.773 | %17,0 | %18,0 | %23,1 |
| Taşıt kredisi | 1.625 | %18,0 | %25,3 | %42,9 |
| Para transferi | 3.221 | %19,0 | %32,7 | %46,2 |
| Banka hesabı | 7.331 | %25,0 | %29,0 | %30,2 |
| Bireysel kredi | 598 | %32,0 (%40,5) | %51,7 | — |

- Hiçbir sınıfta 30 kayıtlık en emin dilimin üst sınırı bile %5'in altında değil.
- Bireysel kredide en emin 100 kaydın hatası %32. Testte bu oran %51. Bu sınıfta "Diğer" payı %30,7 ve 2023'te yeni
  sorunlar eklendi. Bu sınıfta otomatik karar verilmemeli.
- Öğrenci ve taşıt kredisinde en emin 100 kayıt iyi görünüyor, ama 300–1.000 kayıta çıkınca hata hızla artıyor.
  Küçük sınıflarda birkaç düzine kayıtla verilen güvenin yanıltıcı olacağını gösteriyor.
- Konut kredisi en tutarlı sınıf: en emin 1.000 kayıtta %8,6. Sorun düzeyinde güvence verilmeye en yakın sınıf bu.

## 7. Akademik notlar

- Test hiçbir seçimde kullanılmadı. Eşikler, ızgaralar, yöntem kuralları ve ana yöntem kuralı (C1 ve C2 arasından
  VAL-B kapsamı yüksek olan) çalıştırmadan önce betiğin başında sabitlendi.
- Sorun modelleri Aşama 3 ayarlarıyla, aynı eğitim verisinde yeniden eğitildi; deterministik.
- Yeni 2021 verisi hiçbir modelin eğitiminde kullanılmadı. Ürün ve sorun modelleri yalnızca 2017–2020'den öğrendi.
- Aşama 1–3 sonuçları ve dosyaları değiştirilmedi. Eski ürün politikası A0 olarak karşılaştırmaya eklendi.
- Kaydedilen politika (`joint_policy.joblib`, GitHub'a gitmez) şu an tüm kayıtları HUMAN_REVIEW'a gönderiyor.
  Kayıttan yeniden yüklenen politikanın kararları betikteki kararlarla aynı (betikte kontrol ediliyor).

## 8. Sonraki adımlar için öneriler (henüz yapılmadı)

1. **Ürün için otomatik yönlendirme, sorun için uzman.** Ürün kararı %3,6 hatayla otomatikleşebiliyor. Kademeli
   bir iş akışında ürün kuyruğa otomatik atanır, sorun etiketini uzman verir. Bu, "çift" hedefi yerine iki ayrı
   karar hedefi tanımlamak demek; araştırma hedefinde bir değişiklik.
2. **Kredi raporu sorunları için çok etiketli bakış.** Hatanın büyük kısmı "Incorrect information", "Improper use" ve
   "investigation" arasındaki karışma. Tüketici bunlardan birini seçiyor ama metin çoğu zaman birden fazlasını anlatıyor.
   Bu karışma sınıflandırıcıdan çok etiket tanımından kaynaklanıyor olabilir. Küçük bir örneklemde insan etiketiyle
   üst sınır ölçülebilir.
3. **Daha güçlü sorun modeli.** Daha fazla eğitim verisi (2017–2020'nin tamamı, ~1 milyon kayıt) ya da DistilBERT.
   Bunlar eğitimi değiştirdiği için ayrı bir deney olarak ele alınmalı.
