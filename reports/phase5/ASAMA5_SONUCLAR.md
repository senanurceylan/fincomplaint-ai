# Aşama 5: Kademeli insan denetimli sistem ve backend

Aşama 4'ün sonucu değişmedi: ürün + sorun çiftinde %5 ortak hata hedefi 2021 doğrulamasında hiçbir yöntemle
sağlanamadı ([ASAMA4_SONUCLAR.md](../phase4/ASAMA4_SONUCLAR.md)). Aşama 5 tasarımı bu sonuca göre kuruldu.
Sistem, sorunu otomatik atamaya çalışmıyor.

## Karar mekanizması

```
şikâyet ─► ürün modeli (isotonic kalibre güven)
             ├─ güven ≥ 0,83 ─► ürün kuyruğuna otomatik atama (NEEDS_ISSUE_REVIEW)
             └─ güven < 0,83 ─► uzman ürün inceleme kuyruğu (NEEDS_PRODUCT_REVIEW)
                                   └─ uzman ürünü onaylar/düzeltir ─► ürün kuyruğu
ürün kuyruğu ─► model o ürün için Top-3 sorun önerir ─► uzman nihai sorunu seçer (COMPLETED)
uzman ürünü değiştirirse ─► Top-3 yeni ürünün sorun modeliyle yeniden hesaplanır ve kaydedilir
```

- **Eşik 0,83 ve %5 hedefi yalnızca ürün hatası içindir.** Sorun sınıflandırmasına herhangi bir hata garantisi
  uygulanmıyor ve iddia edilmiyor. Sorunu her zaman uzman seçiyor.
- **"Otomatik" ürün kuyruğuna atama demek; ürün + sorun çiftinin otomasyonu değil.** Otomatik atanan şikâyet de sorun
  seçimi için uzmana gidiyor.
- Ürün politikası Aşama 2–3 baseline'ı (isotonic, eşik 0,83), değiştirilmedi.

## 1. Ürün kuyruğu ataması (baseline politika, yalnızca ürün)

Test 2022–2025 (43.934 kayıt). Eşik yalnızca 2021 doğrulamasında seçildi (Aşama 2–3). Aynı sonuç Aşama 3'te de
raporlandı. Burada `models/` altındaki dışa aktarılmış dosyalarla yeniden ölçüldü.

| Test | 2022 | 2023 | 2024 | 2025 | Tümü |
|---|---|---|---|---|---|
| Ürün kuyruğuna otomatik atanan | %41,7 | %38,7 | %39,2 | %37,2 | %39,2 (17.230) |
| Bu kayıtlarda ürün hatası | %2,7 | %3,1 | %4,1 | %4,6 | %3,6 |
| Ürünü uzmana giden | 6.392 | 6.720 | 6.687 | 6.905 | 26.704 |
| Sorunu uzmana giden | 10.963 | 10.971 | 11.000 | 11.000 | 43.934 (hepsi) |

## 2. Sorun önerileri: Top-1 ve Top-3

İki senaryo ayrı ölçüldü:
- **Doğru ürün:** öneriler gerçek ürünün sorun modelinden geliyor. Uzmanın ürünü doğru belirlediği ya da düzelttiği durum.
- **Tahmin edilen ürün:** öneriler modelin tahmin ettiği ürünün sorun modelinden geliyor. Ürün yanlışsa önerilen
  sorunlar başka ürünün sorunları olduğu için isabet sayılmıyor.

Sorun sınıfları yalnızca eğitimden kuruldu (84 sınıf, ürün başına 5–16 sınıf, nadir sorunlar "Diğer").

| Test (43.934) | Top-1 | Top-3 |
|---|---|---|
| Doğru ürün | 0,564 | **0,929** |
| Tahmin edilen ürün | 0,488 | 0,802 |

Ürün kararına göre ayrılmış test sonuçları:

| Grup | Kayıt | Doğru ürün: Top-1 / Top-3 | Tahmin edilen ürün: Top-1 / Top-3 |
|---|---|---|---|
| Ürün kuyruğuna otomatik atanan | 17.230 | 0,576 / 0,960 | 0,559 / 0,931 |
| Ürünü uzmana giden | 26.704 | 0,557 / 0,909 | 0,442 / 0,720 |

Ürünü uzmana giden kayıtlarda tahmin edilen ürünün Top-3 isabeti 0,720. Uzman ürünü düzelttiğinde bu değer
0,909'a çıkıyor (doğru ürün senaryosu). Önerilerin yeni ürüne göre yeniden hesaplanması bu yüzden gerekli.
Bu fark, uzmanın ürünü her zaman doğru düzelttiği varsayımına dayanıyor.

Yıllara göre (test):

| | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|
| Doğru ürün Top-1 / Top-3 | 0,574 / 0,941 | 0,575 / 0,930 | 0,566 / 0,935 | 0,543 / 0,909 |
| Tahmin edilen ürün Top-1 / Top-3 | 0,498 / 0,818 | 0,499 / 0,806 | 0,494 / 0,815 | 0,461 / 0,770 |

2021 doğrulamasında (eski 11 bin kayıtlık örneklem hariç, 76.602 kayıt): doğru ürünle 0,616 / 0,930, tahmin edilen
ürünle 0,508 / 0,762.

Ürün bazında (test, doğru ürün; `issue_topk_by_product_test.csv`):

| Ürün | Sorun sınıfı | Top-1 | Top-3 |
|---|---|---|---|
| Kredi raporu | 7 | 0,555 | 0,975 |
| Banka hesabı | 10 | 0,643 | 0,953 |
| Öğrenci kredisi | 5 | 0,753 | 0,948 |
| Konut kredisi | 11 | 0,711 | 0,923 |
| Taşıt kredisi | 7 | 0,561 | 0,879 |
| Borç tahsilatı | 10 | 0,538 | 0,863 |
| Kredi kartı | 16 | 0,577 | 0,805 |
| Bireysel kredi | 9 | 0,460 | 0,799 |
| Para transferi | 9 | 0,408 | 0,696 |

Top-3 isabetin yüksek olması kısmen sınıf sayısının azlığından geliyor. Kredi raporunda 7 sınıf var ve üç büyük sorun
kayıtların çoğunu kapsıyor. Para transferi ve bireysel kredide öneriler belirgin şekilde daha zayıf.

## 3. Ayrı deney: genişletilmiş 2021 ile ürün yeniden kalibrasyonu (backend'de kullanılmıyor)

Isotonic kalibratör VAL-A'da (82.043) yeniden öğrenildi. Eşik VAL-B'de, eski örneklem hariç 76.602 kayıtta, Aşama 2
kuralıyla seçildi (ürün hatası %95 üst sınırı ≤ %5, Bonferroni 99 eşik). Seçilen eşik 0,81. Test yalnızca ölçüm için
kullanıldı.

| Ürün kuyruğu otomasyonu / ürün hatası | VAL-B | Test | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|
| Baseline (eşik 0,83) | %35,5 / %4,1 | %39,2 / %3,6 | %41,7 / %2,7 | %38,7 / %3,1 | %39,2 / %4,1 | %37,2 / %4,6 |
| Yeniden kalibre (eşik 0,81) | %38,4 / %4,4 | %42,8 / %3,8 | %45,5 / %2,9 | %42,6 / %3,3 | %42,9 / %4,2 | %40,2 / **%4,8** |

Yeniden kalibrasyon ürün kuyruğu otomasyonunu 3,6 puan artırıyor, hatayı da 0,2 puan yükseltiyor.
2025'te hata %4,8'e çıkıyor ve %95 aralığının üst ucu %5,5. Baseline korundu. Bu sonuç yalnızca ayrı bir karşılaştırma.

## 4. Uzman zamanı

Gerçek bir kullanıcı deneyi yapılmadığı için uzman zaman kazancı ölçülmedi ve bu konuda süre verilmiyor.
Ölçülebilen tek şey iş yükü: testte ürün kararının %39,2'si uzmana gelmiyor. Sorun kararlarının tamamı uzmanda.
Backend, ileride kullanıcı deneyi yapılabilsin diye her uzman kararını zaman damgası, seçilen önerinin sırası ve
model önerisiyle birlikte kaydediyor (`reviews`, `events`).

## 5. Backend

| Uç nokta | Rol | İşlev |
|---|---|---|
| `GET /health` | — | Sağlık kontrolü |
| `GET /model/info` | hepsi | Model sürümü, ürün eşiği, ürün ve sorun sınıfları, kapsam notu |
| `POST /analyze` | hepsi | Kaydetmeden ürün tahmini, güven kararı ve Top-3 |
| `POST /complaints` | intake, admin | Kaydet + analiz + ürün kuyruğu ataması ya da ürün incelemesi |
| `GET /complaints/{id}` | hepsi | Durum. Metni yalnızca expert/admin görür; intake yalnızca kendi kaydını görür |
| `GET /complaints/{id}/history` | expert, admin | Tahminler, uzman kararları, olaylar |
| `GET /complaints/{id}/issue-suggestions?product=` | expert, admin | Başka ürün için Top-3 önizleme (kaydedilmez) |
| `POST /complaints/{id}/product` | expert, admin | Ürünü onayla/düzelt; değişirse Top-3 yeniden hesaplanır |
| `POST /complaints/{id}/issue` | expert, admin | Nihai sorunu seç; ürünün geçerli sorun sınıflarından biri olmalı |
| `GET /review/product-queue` | expert, admin | Ürünü uzmanın belirleyeceği şikâyetler |
| `GET /queues`, `GET /queues/{ürün}` | expert, admin | Kuyruk sayıları, ürün kuyruğu (sayfalı) |
| `POST /users` | admin | Kullanıcı oluştur, token bir kez gösterilir |

Veri modeli (PostgreSQL, `src/fincomplaint/api/models.py`):

| Tablo | İçerik |
|---|---|
| `users` | Rol, token SHA256, aktif/pasif |
| `complaints` | Metin, durum, güncel ürün kuyruğu, ürünün kaynağı (MODEL_AUTO / EXPERT), nihai sorun |
| `predictions` | Her model çıktısı (gönderim ve ürün değişikliği), değişmez kayıt |
| `reviews` | Uzman kararları: aşama, onay/düzeltme/seçim, model önerisi, önceki/yeni değer, Top-3 sırası |
| `events` | Yalnızca eklenen olay geçmişi; aktör NULL ise sistem/model |

Örnek istek ve yanıtlar: [API_ORNEKLERI.md](API_ORNEKLERI.md). Bunlar gerçek sunucuya (uvicorn + PostgreSQL 16 + gerçek
modeller), elle yazılmış metinlerle gönderildi. Kurulum: [docs/BACKEND_KURULUM.md](../../docs/BACKEND_KURULUM.md).

## 6. Testler

| Komut | Sonuç |
|---|---|
| `python -m pytest -q` (SQLite, yerel gerçek modellerle) | 65 geçti |
| `TEST_DATABASE_URL=postgresql+psycopg://… python -m pytest -q` (PostgreSQL 16.15) | 65 geçti |
| GitHub Actions: SQLite + PostgreSQL 16 servisi | başarılı (f04df38, run 41212106373) |

API testleri (`tests/test_api.py`, 15 test):
- Yetki: token yok/yanlış/pasif → 401; rol dışı işlem → 403; intake başkasının kaydını göremez, metni göremez.
- İş akışı: güvenilir ürün → ürün kuyruğu ama sorun boş; güvensiz ürün → ürün incelemesi.
- Ürün belirlenmeden sorun seçimi → 409. Tamamlanmış kayıt değiştirilemez.
- Ürün düzeltmesi Top-3'ü yeni ürüne göre yeniden hesaplıyor; eski ürünün sorunu reddediliyor (422).
- Geçmişin sırası ve içeriği, sayfalama, bilinmeyen kimlik/ürün.

Model güvenliği testleri (`tests/test_engine_security.py`):
- Manifest dışı dosya, klasör dışına çıkma ve değiştirilmiş dosya (SHA256) reddediliyor.
- Yerel gerçek modeller varsa uçtan uca analiz testi çalışıyor; CI'da model olmadığı için atlanıyor.

## Akademik notlar

- Test hiçbir seçimde kullanılmadı. Bu aşamada yeni eşik ya da yöntem seçilmedi; tek seçim, ayrı deneydeki
  yeniden kalibrasyon eşiği ve o da yalnızca VAL-B'de yapıldı.
- Aşama 1–4 dosyaları ve sonuçları değiştirilmedi.
- Sorun önerilerindeki skorlar kalibre edilmiş olasılık değil, yalnızca sıralama için kullanılıyor. API yanıtında da
  bu belirtiliyor.
