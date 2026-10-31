# Kalibrasyon kararı ve sınıf başına eşik deneyi (veri v2)

Komut: `python scripts/class_threshold_experiment.py`. Ham çıktılar `class_threshold_results.json` ve `per_class.csv`,
grafik `auto_share_by_class.png`.

## Ana yöntem

Sena'nın 31 Ekim 2026 kararıyla **ana yöntem isotonic**, eşik global temkinli eşik **0,83**. Bu eşik yalnızca 2021
doğrulama verisinin OOF olasılıklarıyla, %5 hata hedefi ve %95 üst güven sınırıyla seçildi. Politika dosyası
`reports/v2/decision_main/` altında (`.joblib` GitHub'a gitmez, ayarlar `.json`).

Önceden tanımlı seçim kuralı (`20710b0`) ve onun temperature seçimi `reports/v2/phase2/` altında olduğu gibi duruyor.
Temperature karşılaştırma modeli olarak raporlanmaya devam ediyor. Isotonic, kuralın sınıf recall kapısını geçemedi
(doğrulamada borç tahsilatı recall'u −0,10). Bu bilinen bir ödünleşim olarak kabul edildi.

## Deney tasarımı

Ayarlar deneyden önce sabitlendi: hata hedefi %5, alpha 0,05, eşik ızgarası 0,01–0,99, en az 30 otomatik doğrulama kaydı.

| Politika | Nasıl seçilir | Az örnekli sınıf koruması |
|---|---|---|
| `global_ucb` (ana) | Tüm kayıtlarda hatanın %95 üst sınırı ≤ %5 olan en düşük tek eşik | Yok (genel hata garantisi) |
| `class_ucb` | Her tahmin edilen sınıfta ayrı ayrı üst sınır ≤ %5; Bonferroni 9 sınıf × 99 eşik; en az 30 kayıt | Güvence verilemeyen sınıfın eşiği 1,0 olur (hepsi uzmana) |
| `class_empirical_UNSAFE` | Her sınıfta gözlenen hata ≤ %5 (güven sınırı yok) | Yok; yanlış güvenin ne kadar büyük olabileceğini göstermek için |

## Sonuçlar (isotonic)

| Politika | Doğr. otomatik | Doğr. hata | Test otomatik | Test hata | Test uzman yükü |
|---|---|---|---|---|---|
| **global_ucb (ana, 0,83)** | %34,9 | %3,8 | **%39,2** | **%3,6** | 26.704 |
| class_ucb | %20,0 | %3,1 | %28,4 | %3,0 | 31.457 |
| class_empirical_UNSAFE | %41,2 | %5,0 | %45,4 | %4,3 | 23.982 |

Test yıllarına göre otomatik pay / hata:

| Politika | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|
| global_ucb | %41,7 / %2,7 | %38,7 / %3,1 | %39,2 / %4,1 | %37,2 / %4,6 |
| class_ucb | %29,3 / %1,7 | %26,9 / %2,6 | %29,5 / %3,5 | %27,9 / %4,2 |
| class_empirical_UNSAFE | %48,2 / %3,2 | %45,1 / %3,7 | %45,9 / **%5,0** | %42,4 / **%5,3** |

Sınıf bazlı (test, isotonic). Gösterim: otomatiğe giden payı / otomatik yönlendirilen tahminlerin hatası.
Recall üç politikada da aynı, çünkü eşik tahmini değiştirmiyor.

| Sınıf | Recall | global_ucb | class_ucb | class_empirical |
|---|---|---|---|---|
| Kredi raporu | 0,946 | %49,3 / %3,1 | %46,2 / %3,0 | %57,6 / %3,6 |
| Konut kredisi | 0,916 | %64,0 / %4,2 | %0,5 / — | %79,4 / **%6,7** |
| Öğrenci kredisi | 0,730 | %28,7 / %0,9 | %1,6 / — | %4,7 / %0,0 |
| Kredi kartı | 0,718 | %23,6 / %4,1 | %2,7 / — | %36,6 / **%6,3** |
| Borç tahsilatı | 0,613 | %22,2 / %4,4 | %3,9 / — | %31,0 / **%6,9** |
| Banka hesabı | 0,789 | %17,4 / **%7,0** | %0,2 / — | %9,4 / %3,3 |
| Para transferi | 0,747 | %14,7 / **%13,9** | %0,0 / — | %9,2 / **%11,3** |
| Taşıt kredisi | 0,614 | %15,0 / %3,0 | %3,1 / — | %6,6 / %0,0 |
| Bireysel kredi | 0,414 | %12,1 / **%11,9** | %2,8 / — | %12,1 / **%9,5** |

class_ucb'de yalnızca kredi raporu otomatik yönlendirilebiliyor; diğer sınıflar "—", çünkü o sınıf olarak tahmin
edilip otomatik giden kayıt yok. Küçük de olsa bir pay görünmesinin nedeni, başka sınıfa ait bazı kayıtların yanlışlıkla
kredi raporu olarak tahmin edilip otomatik gitmesi.

## Bulgular

1. **Güvenceli sınıf başına eşik uzman yükünü azaltmadı, artırdı** (26.704 → 31.457). 2021 doğrulamasında yalnızca
   kredi raporu sınıfı, Bonferroni düzeltmeli %95 üst sınırı %5'in altına indirecek kadar örneğe sahip.
   Diğer sekiz sınıfta güvence verilemediği için hepsi uzmana gidiyor. Yani koruma çalışıyor ama bedeli yüksek.
2. **Güvencesiz sınıf başına eşik yanlış güven üretiyor.** Doğrulamada her sınıf %5'te görünürken testte 2024–2025'te
   genel hata %5'i aşıyor; konut kredisi, kredi kartı, borç tahsilatı ve para transferinde otomatik hata %6–11.
   Doğrulamada taşıt kredisi eşiği 6, öğrenci kredisi eşiği 4 kayda dayanıyor.
3. **Global eşik genel hatayı tutuyor ama sınıf içinde tutmuyor.** Ana politikada para transferi (%13,9), bireysel
   kredi (%11,9) ve banka hesabı (%7,0) olarak otomatik yönlendirilen tahminlerin hatası %5'in üstünde. Kredi
   raporunun düşük hatası ortalamayı aşağı çekiyor. Bu, ana politikanın raporlanması gereken bir sınırı.
4. Temperature ile de aynı tablo: class_ucb otomasyonu %11,6'dan %14,2'ye çıkarıyor ama yalnızca kredi raporu otomatik.

## Öneri (ana modele eklenmedi)

Sınıf başına eşiği güvenceyle kullanmak için daha büyük bir doğrulama kümesi gerekiyor. 2021 yılında tekrarsız
164.623 metinli şikâyet var ama alt kümede yalnızca 11.000'i kullanılıyor. Doğrulama-yalnız kalibrasyon kümesini
2021'in tamamına genişletmek, testi ve eğitimi değiştirmeden sınıf başına güvence verebilir.
Bu, ayrı bir deney olarak önerilir.
