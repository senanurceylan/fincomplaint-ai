# Aşama 8: M2 uyumluluk denetimi ve pilot deney planı

Ortam: MacBook Air M2, 16 GB, macOS 14 veya üstü (torch 2.15 Mac paketi macOS 14 ister), Python 3.13 (arm64).
Ön koşul: veri paketi kurulu ve `make_splits.py` Mac'te aynı içerik SHA256'sını verdi
(paketteki `KURULUM_MAC_VERI.md`; protokol: [DENEY_PROTOKOLU.md](DENEY_PROTOKOLU.md)).

Pilot bir **mühendislik denemesidir**, bilimsel sonuç değildir. Tam veri setinde eğitim yapılmaz. K, D_HP ve TEST
yüklenmez. Pilot sonucu hiçbir hiperparametre, eşik ya da yöntem seçiminde kullanılmaz. Tek istisna önceden yazıldı
(aşağıda "Pilotun verebileceği kararlar").

## 8.0 Uyumluluk denetimi (~5 dk, ilk çalıştırmada model indirme dahil)

```bash
cd ~/Documents/GitHub/fincomplaint-ai
source .venv-phase8/bin/activate
python scripts/phase8/check_env.py
```

Denetlenenler ve geçme ölçütü:

| Denetim | Geçer |
|---|---|
| `platform.machine()` | `arm64` |
| Paket sürümleri | `requirements-lock.txt` + `requirements-phase8.txt` ile birebir (uyuşmayan: yok) |
| MPS | `mps_built` ve `mps_available` true; 512×512 matris çarpımı CPU'yla fark < 1e-2 |
| DistilBERT | Hugging Face'ten iner, yaklaşık 67 M parametre; aynı ağırlıklarla CPU–MPS logit farkı < 1e-3; commit kimliği kaydedilir |
| Bellek/hız | max_len 256 ve 512, batch 8/16/32: tek ileri+geri adım süresi ve MPS belleği; bellek yetmezliği yakalanır |
| Disk | en az 10 GB boş |

Çıktı: `reports/phase8/pilot/env_check.json` ve ekranda `SONUÇ: UYUMLU` ya da sorun listesi.

## 8.1 Pilot eğitim (~30–60 dk tahmini)

```bash
caffeinate -i python scripts/phase8/pilot.py      # caffeinate: Mac uykuya geçmesin; şarja takılı olsun
```

| Ayar | Değer |
|---|---|
| Eğitim verisi | TRAIN'den ürün katmanlı 2.000 kayıt (seed 42) |
| Sağlık verisi | D_ES'ten ürün katmanlı 1.000 kayıt |
| Yapılandırma | lr 3e-5, 1 epoch, batch 16 × birikim 2 (etkin 32), fp32, sınıf ağırlıklı kayıp |
| max_len | 256 ve 512 (ikisi de ayrı, sıfırdan) |

Ölçülenler: batch süresi, MPS belleği (en yüksek), süreç belleği, kesilen metin payı, çıkarım hızı;
bunlardan tam eğitim süresi tahmini (epoch başına ve yapılandırma başına en fazla 4 epoch).

Geçme ölçütü (yalnızca hatasız çalışma için):

- kayıp düşüyor (son beşte birin ortalaması < ilk beşte birin ortalaması), NaN yok;
- D_ES alt kümesinde log-loss < ln 9 (bilgisiz tahmin) ve macro-F1 > çoğunluk tahmininin macro-F1'i;
- bellek yetmezliği yok.

Çıktı: `reports/phase8/pilot/pilot_results.json` ve `pilot_log.txt`. Bu iki dosyayı ve `env_check.json`'u
proje sohbetine yükle. Değerlendirip pilot raporunu ve `ON_KAYIT.md` taslağını hazırlarım.

## Pilotun verebileceği kararlar (önceden yazılı, yalnızca bunlar)

1. **Batch:** max_len 512'de batch 16 bellek yetmezliği verirse 8 × birikim 4 (etkin batch 32 aynı kalır).
2. **max_len 512:** batch 8'de de sığmazsa ya da yapılandırma başına tahmini süre 8 saati aşarsa ızgara
   max_len 256 ile 3 yapılandırmaya iner.
3. **Takvim:** toplam süre tahminine göre tam eğitimin gece gece hangi sırayla çalışacağı.

Pilotun D_ES doğruluğu hiçbir kararda kullanılmaz.

## Bulutta yapılan kod yolu denemesi (5 Aralık 2026)

Bulutta GPU yok ve Hugging Face erişimi kapalı. Bu yüzden betikler rastgele başlatılmış küçük bir DistilBERT
(indirme yok, `--smoke`) ile CPU'da çalıştırıldı. Gerçek veri bölmeleri yüklendi, eğitim döngüsü çalıştı, kayıp
düştü, sağlık denetimleri ve TEST kilidi beklendiği gibi davrandı. Bunun gerçek DistilBERT veya M2 hakkında bir
ölçüm olmadığına dikkat: süre ve bellek yalnızca Mac'te ölçülecek.

## Sonraki onay kapısı

Pilot → pilot raporu + `ON_KAYIT.md` (DistilBERT commit kimliği, paket sürümleri, batch kararı, ızgara) →
**Sena onayı** → tam eğitim (8.3).
