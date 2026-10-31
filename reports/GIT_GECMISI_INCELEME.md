# Git geçmişindeki model dosyalarının güvenlik incelemesi

Tarih: 31 Ekim 2026. Karar: **Geçmiş değiştirilmedi (force push yapılmadı).** İncelemede zorunlu bir güvenlik nedeni bulunmadı.

## Hangi dosyalar

Commit `0ffcb4b` yanlışlıkla iki dosya içeriyor; `e21c5d7` ile güncel depodan çıkarıldılar. Depo geçmişinde
model, veri veya sıkıştırılmış veri dosyası içeren başka commit yok (`git log --all -- '*.joblib' '*.pkl' '*.parquet' '*.zip' '*.csv.gz'`).

| Dosya | Boyut | SHA256 | İçerik |
|---|---|---|---|
| `reports/v2/baseline/model.joblib` | 22,7 MB | `1fbfe7db…2e25` | scikit-learn Pipeline: TfidfVectorizer + LogisticRegression |
| `reports/v2/phase2/decision_policy.joblib` | 22,7 MB | `a772e10d…b3ed` | DecisionPolicy: aynı modelin dondurulmuş kopyası + temperature kalibratörü + eşik 0,99 |

## Ne kontrol edildi

Dosyalar `git show 0ffcb4b:<yol>` ile geçmişten çıkarılıp yüklendi ve içerikleri incelendi.

1. **Nesne yapısı:** Yalnızca TF-IDF sözlüğü (`vocabulary_`, 200.000 terim), IDF ağırlıkları, lojistik regresyon
   katsayıları, kalibrasyon parametresi ve ayar sözlüğü (`method`, `threshold`, göreli model yolu) var.
   `stop_words_` özniteliği (kesilen nadir terimler) bu scikit-learn sürümünde saklanmıyor, boş.
2. **Şikâyet metni:** Tam metin yok. En uzun terim 69 karakter; terimlerin 14.711'i tek kelime, 185.289'u iki kelimelik
   ifade. `min_df=3` olduğu için her terim en az 3 farklı şikâyette geçiyor.
3. **Kişisel bilgi kalıpları** (sözlükte düzenli ifade araması):
   e-posta 0 · URL 0 · telefon 0 · SSN 0 · kart numarası 0 · 7+ haneli sayı 3, hepsi bir yasa maddesi numarası
   (`1681623`, "15 USC 1681s-2(3)" ifadesinin parçası). 4+ haneli terimlerin çoğu yıl (2016, 2017…).
   CFPB'nin maskelediği bilgiler sözlükte yalnızca `xxxx` / `xx` olarak duruyor.
4. **Gizli anahtar:** İki dosyanın ham baytlarında `password`, `token`, `secret`, `api_key`, `Bearer`, özel anahtar
   başlığı, `/home/` yolu ve e-posta adresi arandı. Bulunanlar yalnızca sözlük terimleri ("password", "change password")
   ve scikit-learn parametre adları (`token_pattern`, `tokenizer`). Anahtar, kimlik bilgisi veya yerel yol yok.

## Değerlendirme

- Model dosyaları CFPB'nin zaten kamuya açık yayımladığı ve kişisel bilgileri maskelediği metinlerden türetilmiş,
  en az 3 şikâyette geçen sık ifadeleri ve sayısal ağırlıkları içeriyor.
- Müşteri metni, gizli anahtar veya tanımlanabilir kişisel bilgi bulunmadı.
- Sorun yalnızca boyut (~45 MB). Bu bir güvenlik nedeni değil, bu yüzden geçmiş korunuyor.

## Tekrarı önlemek için

- `.gitignore`: `*.joblib`, `*.parquet`, `*.zip` ve `reports/**/model.joblib` gibi alt klasörleri de kapsayan kurallar.
- `tests/test_repo_hygiene.py`: model veya veri dosyası, 2 MB'tan büyük dosya ya da ham örnek metin dosyası
  (`examples.md`) depoya girerse CI başarısız olur.
