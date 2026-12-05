"""Aşama 8 (DistilBERT karşılaştırması): veri bölmelerini üret ve sızıntı denetimi yap.

Bu betik model EĞİTMEZ ve test kümesinde hiçbir model çalıştırmaz. Yalnızca hangi kaydın hangi amaçla kullanılacağını
sabitler ve bölmeler arasında çakışma olmadığını denetler. Sonuçlara bakılmadan, eğitimden önce çalıştırılır.

Bölmeler (TF-IDF + LR temel modeliyle aynı v2 veri sürümü ve aynı zaman ayrımı):
- TRAIN   2017–2020, data/subset_v2.parquet (43.893). DistilBERT ağırlıkları yalnızca bununla öğrenir.
- D_ES    2021, val2021_full'dan, K ile çakışmayan kayıtlardan ürün katmanlı 10.000 (seed 42).
          Yalnızca epoch sonu doğrulaması ve erken durdurma (en iyi checkpoint) için.
- D_HP    2021, aynı havuzdan D_ES ile çakışmayan ürün katmanlı 10.000 (seed 42).
          Yalnızca hiperparametre yapılandırması seçimi için (her yapılandırmanın en iyi checkpoint'i burada kıyaslanır).
- K       2021, data/subset_v2.parquet'in 2021 kısmı (10.964). Temel modelin 0,83 eşiğini seçtiği küme.
          Yalnızca isotonic kalibrasyon (5 katlı OOF) ve temkinli eşik seçimi için; eğitim/erken durdurma/HP'de kullanılmaz.
- TEST    2022–2025, data/subset_v2.parquet (43.934). Ön kayıttan sonra, seçilen tek model için bir kez.

Çalıştır: python scripts/phase8/make_splits.py
Çıktı:    data/phase8/splits.parquet (complaint_id, split; GitHub'a gitmez) ve reports/phase8/splits_manifest.json
"""
import argparse
import hashlib
import json
import re
import sys
from itertools import combinations
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.prepare import add_labels, clean_text, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--subset", default="data/subset_v2.parquet")
parser.add_argument("--valid-full", default="data/val2021_full.parquet")
parser.add_argument("--n-es", type=int, default=10_000)
parser.add_argument("--n-hp", type=int, default=10_000)
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--out", default="data/phase8/splits.parquet")
parser.add_argument("--manifest", default="reports/phase8/splits_manifest.json")
args = parser.parse_args()

EXPECTED_SHA = {"subset_v2": "19ecbf9d", "val2021_full": "f9028a7e"}
_ALNUM = re.compile(r"[^a-z0-9]+")


def file_sha(path) -> str:
    d = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            d.update(chunk)
    return d.hexdigest()


def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def alnum(s: str) -> str:
    return _ALNUM.sub("", s.lower())


def stratified_take(df: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    """Ürün oranlarını koruyarak tam n kayıt seç (en büyük kalan yöntemi; deterministik)."""
    share = df["label"].value_counts(normalize=True).sort_index() * n
    k = share.astype(int)
    rest = n - int(k.sum())
    k[(share - k).sort_values(ascending=False, kind="mergesort").index[:rest]] += 1
    parts = [g.sample(n=int(k[lab]), random_state=seed) for lab, g in df.groupby("label", sort=True)]
    return pd.concat(parts).sort_values("complaint_id", kind="mergesort")


sha = {"subset_v2": file_sha(args.subset), "val2021_full": file_sha(args.valid_full)}
for name, prefix in EXPECTED_SHA.items():
    if not sha[name].startswith(prefix):
        sys.exit(f"HATA: {name} SHA256 beklenen sürüm değil ({sha[name][:12]}…). DATA.md ile karşılaştır.")

# Temel modelle birebir aynı yükleme yolu (Aşama 1–2 betikleri)
df = add_labels(normalize(pd.read_parquet(args.subset)), "v2")
train, K, test = time_split(df, "2020-12-31", "2021-12-31")

val = pd.read_parquet(args.valid_full)
val["date_received"] = pd.to_datetime(val["date_received"])
recleaned = val["narrative"].map(clean_text)
text_mismatch = int((recleaned != val["text"]).sum())
# D havuzu: K'da olmayan 2021 kayıtları. val2021_full temiz metinle tekilleştirildi; burada ayrıca yalnız harf/rakam
# metni TRAIN, K veya TEST'teki bir kayıtla aynı olanlar da çıkarılır (noktalama/boşluk farkı olan kopyalar).
val["alnum_sha"] = val["text"].map(lambda s: h(alnum(s)))
fixed_alnum = set(pd.concat([train["text"], K["text"], test["text"]]).map(lambda s: h(alnum(s))))
not_k = val[~val["complaint_id"].isin(set(K["complaint_id"]))]
pool = not_k[~not_k["alnum_sha"].isin(fixed_alnum)]
d_es = stratified_take(pool, args.n_es, args.seed)
rest = pool[~pool["complaint_id"].isin(set(d_es["complaint_id"])) & ~pool["alnum_sha"].isin(set(d_es["alnum_sha"]))]
d_hp = stratified_take(rest, args.n_hp, args.seed)

splits = {"TRAIN": train, "D_ES": d_es, "D_HP": d_hp, "K": K, "TEST": test}
cols = ["complaint_id", "date_received", "label", "narrative", "text"]
splits = {k: v[cols].reset_index(drop=True) for k, v in splits.items()}

# ---- Sızıntı denetimi ----
keys = {}
for name, part in splits.items():
    keys[name] = {
        "complaint_id": set(part["complaint_id"]),
        "raw_sha": set(part["narrative"].map(h)),
        "clean_sha": set(part["text"].map(h)),
        "alnum_sha": set(part["text"].map(lambda s: h(alnum(s)))),
    }
    # Yakın kopya göstergesi: yalnız harf/rakam metnin ilk 200 karakteri (şablon mektuplar). Bilgi amaçlı.
    keys[name]["alnum_prefix200"] = set(part["text"].map(lambda s: h(alnum(s)[:200])))

overlap, near = {}, {}
for a, b in combinations(splits, 2):
    overlap[f"{a}~{b}"] = {k: len(keys[a][k] & keys[b][k]) for k in ("complaint_id", "raw_sha", "clean_sha", "alnum_sha")}
    near[f"{a}~{b}"] = len(keys[a]["alnum_prefix200"] & keys[b]["alnum_prefix200"])

within_dup = {n: int(p["complaint_id"].duplicated().sum()) for n, p in splits.items()}
dates = {n: [str(p["date_received"].min().date()), str(p["date_received"].max().date())] for n, p in splits.items()}
ok_time = (dates["TRAIN"][1] <= "2020-12-31" and all(dates[n][0] >= "2021-01-01" and dates[n][1] <= "2021-12-31"
           for n in ("D_ES", "D_HP", "K")) and dates["TEST"][0] >= "2022-01-01")
labels = sorted(splits["TRAIN"]["label"].unique())
ok_labels = all(set(p["label"].unique()) <= set(labels) for p in splits.values())
# TRAIN, K ve TEST temel modelden aynen devralınır (değiştirilmez). Aralarındaki yalnız harf/rakam kopyaları
# Aşama 1'de de vardı; burada yalnızca sayılır ve testte duyarlılık analiziyle raporlanır.
INHERITED = {"TRAIN~K", "TRAIN~TEST", "K~TEST"}
ok_overlap = all(v == 0 for pair_name, pair in overlap.items() for key, v in pair.items()
                 if pair_name not in INHERITED or key != "alnum_sha")
inherited_alnum = {p: overlap[p]["alnum_sha"] for p in sorted(INHERITED)}
ok_counts = (len(splits["TRAIN"]), len(splits["K"]), len(splits["TEST"])) == (43_893, 10_964, 43_934)

checks = {
    "veri_surumu_sha": True,
    "temel_bolme_sayilari_ayni (43893/10964/43934)": ok_counts,
    "zaman_araliklari": ok_time,
    "cakisma_yok (D bolmelerinde 4 olcut; TRAIN/K/TEST arasinda kimlik, ham ve temiz metin)": ok_overlap,
    "bolme_icinde_tekrar_yok": all(v == 0 for v in within_dup.values()),
    "etiketler_egitimde_var": ok_labels,
    "val2021_text_clean_text_ile_ayni": text_mismatch == 0,
}

out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
ids = pd.concat([pd.DataFrame({"complaint_id": p["complaint_id"], "split": n}) for n, p in splits.items()],
                ignore_index=True)
ids.to_parquet(out, index=False)
# Dosya baytları pyarrow sürümüne göre değişebilir; içerik özeti platformdan bağımsızdır (Mac'te karşılaştırma için).
content_sha = h("".join(f"{i},{s}\n" for i, s in sorted(zip(ids["complaint_id"].astype(str), ids["split"]))))

man = {
    "amac": {
        "TRAIN": "DistilBERT ince ayarı (ağırlık güncellemesi)",
        "D_ES": "epoch sonu doğrulama ve erken durdurma (en iyi checkpoint)",
        "D_HP": "hiperparametre yapılandırması seçimi",
        "K": "isotonic kalibrasyon (5 katlı OOF) ve temkinli eşik seçimi (%5 ürün hatası, CP+Bonferroni)",
        "TEST": "ön kayıttan sonra yalnızca bir kez ölçüm",
    },
    "kaynak_sha256": sha,
    "seed": args.seed,
    "sayilar": {n: len(p) for n, p in splits.items()},
    "tarih_araliklari": dates,
    "sinif_dagilimi": {n: p["label"].value_counts().sort_index().to_dict() for n, p in splits.items()},
    "d_havuzu": {"val2021_full": len(val), "K_ile_ortak_kimlik": len(val) - len(not_k),
                 "TRAIN_K_TEST_ile_harf_rakam_kopyasi": len(not_k) - len(pool), "havuz": len(pool)},
    "devralinan_harf_rakam_kopyalari": inherited_alnum,
    "cakisma": overlap,
    "yakin_kopya_bilgi_ilk200_harf_rakam": near,
    "bolme_ici_tekrar_kimlik": within_dup,
    "val2021_text_yeniden_temizleme_farki": text_mismatch,
    "denetimler": checks,
    "splits_dosyasi": {"path": str(out), "sha256": file_sha(out), "icerik_sha256": content_sha},
}
Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
Path(args.manifest).write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

for k, v in checks.items():
    print(("✅" if v else "❌"), k)
print("Sayılar:", man["sayilar"])
print("Devralınan harf/rakam kopyaları:", inherited_alnum, "| D havuzu:", man["d_havuzu"])
print("Yakın kopya (bilgi):", {k: v for k, v in near.items() if v})
print("splits içerik SHA256:", content_sha)
sys.exit(0 if all(checks.values()) else 1)
