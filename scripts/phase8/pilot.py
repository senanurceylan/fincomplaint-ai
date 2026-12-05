"""Aşama 8 adım 8.1: küçük pilot eğitim (MacBook Air M2, MPS). Tam veri setinde eğitim DEĞİLDİR.

Amaç yalnızca mühendislik: MPS'de eğitim döngüsü çalışıyor mu, kayıp düşüyor mu, bellek 16 GB'a sığıyor mu,
tam eğitim ne kadar sürer? Pilot sonuçları hiçbir hiperparametre, eşik ya da yöntem seçiminde KULLANILMAZ.
Tek istisna önceden yazılmıştır: bellek/süre yetmezse batch boyutu ve grad_accum (etkin batch 32 sabit kalır)
ya da ızgaradaki max_len 512'nin uygulanabilirliği.

Kullanılan veri: TRAIN'den ürün katmanlı 2.000 kayıt (eğitim) ve D_ES'ten 1.000 kayıt (sağlık denetimi).
K, D_HP ve TEST yüklenmez.

Çalıştır: python scripts/phase8/pilot.py              (~30–60 dk, Mac M2)
          python scripts/phase8/pilot.py --smoke      (bulutta kod yolu denemesi; rastgele küçük model, indirme yok)
Çıktı:    reports/phase8/pilot/pilot_results.json, pilot_log.txt
"""
import argparse
import json
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bert import Config, predict_logits, tokenize, train  # noqa: E402
from common import class_list, load_splits, pick_device, stratified_sample  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--model", default="distilbert-base-uncased")
parser.add_argument("--device", default="auto")
parser.add_argument("--n-train", type=int, default=2000)
parser.add_argument("--n-es", type=int, default=1000)
parser.add_argument("--max-lens", default="256,512")
parser.add_argument("--lr", type=float, default=3e-5)
parser.add_argument("--batch-size", type=int, default=16)
parser.add_argument("--grad-accum", type=int, default=2)
parser.add_argument("--epochs", type=int, default=1)
parser.add_argument("--smoke", action="store_true")
parser.add_argument("--out", default="reports/phase8/pilot")
args = parser.parse_args()

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
logf = open(out / "pilot_log.txt", "w", encoding="utf-8")


def log(msg):
    print(msg, flush=True)
    logf.write(msg + "\n")
    logf.flush()


import torch  # noqa: E402
from transformers import AutoModelForSequenceClassification, AutoTokenizer  # noqa: E402

device = pick_device(args.device)
log(f"Cihaz: {device} | torch {torch.__version__}")

sp = load_splits(("TRAIN", "D_ES"))
classes = class_list(sp["TRAIN"])
idx = {c: i for i, c in enumerate(classes)}
tr = stratified_sample(sp["TRAIN"], args.n_train, seed=42)
es = stratified_sample(sp["D_ES"], args.n_es, seed=42)
y_tr, y_es = tr["label"].map(idx).to_numpy(), es["label"].map(idx).to_numpy()
majority = float(np.bincount(y_es).max() / len(y_es))
majority_f1 = float(f1_score(y_es, np.full_like(y_es, np.bincount(y_es).argmax()), average="macro",
                             labels=np.arange(len(classes)), zero_division=0))
log(f"Pilot verisi: TRAIN {len(tr)} / D_ES {len(es)} kayıt, {len(classes)} sınıf; en büyük sınıf payı {majority:.3f}")


def fresh_model():
    if args.smoke:
        from smoke import tiny_tokenizer
        from transformers import DistilBertConfig, DistilBertForSequenceClassification
        tok = tiny_tokenizer()
        torch.manual_seed(42)
        m = DistilBertForSequenceClassification(DistilBertConfig(
            vocab_size=tok.vocab_size, dim=64, hidden_dim=128, n_layers=2, n_heads=2,
            num_labels=len(classes), max_position_embeddings=512))
        return tok, m, "smoke-random"
    tok = AutoTokenizer.from_pretrained(args.model)
    torch.manual_seed(42)
    m = AutoModelForSequenceClassification.from_pretrained(
        args.model, num_labels=len(classes), id2label=dict(enumerate(classes)), label2id=idx)
    return tok, m, getattr(m.config, "_commit_hash", None)


FULL = {"TRAIN": 43_893, "D_ES": 10_000, "D_HP": 10_000, "K": 10_964}
results = {"cihaz": str(device), "torch": torch.__version__, "siniflar": classes, "pilot_n": [len(tr), len(es)],
           "en_buyuk_sinif_payi": majority, "cogunluk_macro_f1": majority_f1, "calismalar": []}
for L in [int(v) for v in args.max_lens.split(",")]:
    cfg = Config(model_name=args.model, max_len=L, lr=args.lr, epochs=args.epochs,
                 batch_size=args.batch_size, grad_accum=args.grad_accum)
    log(f"\n=== max_len {L} ===")
    tok, model, commit = fresh_model()
    cfg = replace(cfg, revision=commit)
    row = {"max_len": L}
    try:
        t0 = time.time()
        r = train(cfg, model, tok, tr["text"], y_tr, es["text"], y_es, device, len(classes), log=log)
        row.update(r, ok=True, toplam_saniye=time.time() - t0)
        # Çıkarım hızı (D_ES alt kümesi) ve tam eğitim süresi tahmini
        ids = tokenize(tok, es["text"], L)
        t1 = time.time()
        predict_logits(model, ids, device, cfg.eval_batch_size, tok.pad_token_id)
        inf_per_rec = (time.time() - t1) / len(ids)
        batches_full = math.ceil(FULL["TRAIN"] / cfg.batch_size)
        epoch_min = batches_full * r["median_batch_seconds"] / 60
        eval_min = FULL["D_ES"] * inf_per_rec / 60
        row["tahmin"] = {
            "cikarim_kayit_saniye": round(1 / inf_per_rec, 1),
            "tam_epoch_dk": round(epoch_min, 1),
            "epoch_basina_D_ES_dk": round(eval_min, 1),
            "yapilandirma_basina_en_fazla_4_epoch_saat": round(4 * (epoch_min + eval_min) / 60, 2),
            "D_HP_K_TEST_cikarim_dk": round((FULL["D_HP"] + FULL["K"] + 43_934) * inf_per_rec / 60, 1),
        }
        h = r["history"][-1]
        row["saglik"] = {
            "kayip_dustu": r["loss_last_fifth"] < r["loss_first_fifth"],
            "nan_yok": True,
            # Sınıf ağırlıklı kayıpla doğruluk çoğunluk payının altında kalabilir; bu yüzden bilgisiz tahminle kıyas:
            "D_ES_logloss_bilgisiz_tahminden_dusuk": h["log_loss"] < math.log(len(classes)),
            "D_ES_macroF1_cogunluk_tahmininden_yuksek": h["macro_f1"] > majority_f1,
        }
        log(f"Tahmin: {row['tahmin']}")
        log(f"Sağlık: {row['saglik']}")
    except (RuntimeError, FloatingPointError) as e:
        row.update(ok=False, hata=str(e).splitlines()[0][:300])
        log(f"HATA (max_len {L}): {row['hata']}")
    finally:
        del model
        if device.type == "mps":
            torch.mps.empty_cache()
    results["calismalar"].append(row)

ok = [r for r in results["calismalar"] if r.get("ok")]
results["sonuc"] = ("GEÇTİ" if ok and all(all(r["saglik"].values()) for r in ok) else "İNCELE")
(out / "pilot_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
log(f"\nPilot sonucu: {results['sonuc']} → {out / 'pilot_results.json'}")
log("Not: pilot doğruluğu bilimsel sonuç değildir ve hiçbir seçimde kullanılmaz.")
