"""Aşama 8: DistilBERT ince ayar çekirdeği (sade PyTorch döngüsü; Trainer/accelerate yok, MPS'de davranış açık).

Kurallar (ON_KAYIT.md ile aynı):
- Ağırlıklar yalnızca TRAIN ile güncellenir.
- Erken durdurma / en iyi checkpoint yalnızca D_ES'e göre (macro-F1; eşitlikte log-loss).
- Kayıp: sınıf ağırlıklı çapraz entropi (scikit-learn 'balanced' formülü; TF-IDF + LR temel modeliyle aynı ilke).
- Optimizasyon: AdamW (weight_decay 0,01), %6 doğrusal ısınma + doğrusal azalma, gradyan kırpma 1,0, fp32.
"""
import math
import time
from dataclasses import asdict, dataclass

import numpy as np
from sklearn.metrics import accuracy_score, f1_score

from common import balanced_weights, device_memory_mb, process_rss_mb, set_seed


@dataclass
class Config:
    model_name: str = "distilbert-base-uncased"
    revision: str | None = None          # ön kayıtta sabitlenen Hugging Face commit'i
    max_len: int = 256
    lr: float = 3e-5
    epochs: int = 4
    batch_size: int = 16
    grad_accum: int = 2                  # etkin batch = 32
    weight_decay: float = 0.01
    warmup_ratio: float = 0.06
    patience: int = 1
    seed: int = 42
    eval_batch_size: int = 64

    def tag(self) -> str:
        return f"len{self.max_len}_lr{self.lr:g}"


def tokenize(tokenizer, texts, max_len):
    enc = tokenizer(list(texts), truncation=True, max_length=max_len, padding=False)
    return enc["input_ids"]


def _batches(ids, labels, batch_size, pad_id, order):
    import torch
    for s in range(0, len(order), batch_size):
        idx = order[s:s + batch_size]
        L = max(len(ids[i]) for i in idx)
        x = torch.full((len(idx), L), pad_id, dtype=torch.long)
        m = torch.zeros((len(idx), L), dtype=torch.long)
        for r, i in enumerate(idx):
            x[r, :len(ids[i])] = torch.tensor(ids[i])
            m[r, :len(ids[i])] = 1
        y = None if labels is None else torch.tensor(labels[idx], dtype=torch.long)
        yield x, m, y


def predict_logits(model, ids, device, batch_size, pad_id) -> np.ndarray:
    import torch
    model.eval()
    order = np.argsort([len(t) for t in ids], kind="stable")  # benzer uzunluklar birlikte: daha az dolgu
    out = np.zeros((len(ids), model.config.num_labels), dtype=np.float32)
    with torch.no_grad():
        pos = 0
        for x, m, _ in _batches(ids, None, batch_size, pad_id, order):
            logits = model(input_ids=x.to(device), attention_mask=m.to(device)).logits
            out[order[pos:pos + len(x)]] = logits.float().cpu().numpy()
            pos += len(x)
    return out


def scores(logits: np.ndarray, y: np.ndarray) -> dict:
    z = logits - logits.max(1, keepdims=True)
    p = np.exp(z) / np.exp(z).sum(1, keepdims=True)
    pred = p.argmax(1)
    return {"accuracy": float(accuracy_score(y, pred)),
            "macro_f1": float(f1_score(y, pred, average="macro", labels=np.arange(p.shape[1]), zero_division=0)),
            "log_loss": float(-np.log(np.clip(p[np.arange(len(y)), y], 1e-15, 1)).mean())}


def train(cfg: Config, model, tokenizer, train_texts, y_train, es_texts, y_es, device, n_classes,
          log=print, max_steps: int | None = None, save_best=None) -> dict:
    """Eğit; her epoch sonunda D_ES'te ölç; en iyi checkpoint'i (macro-F1, sonra log-loss) sakla."""
    import torch
    from transformers import get_linear_schedule_with_warmup

    set_seed(cfg.seed)
    pad_id = tokenizer.pad_token_id
    t0 = time.time()
    tr_ids = tokenize(tokenizer, train_texts, cfg.max_len)
    es_ids = tokenize(tokenizer, es_texts, cfg.max_len)
    tok_seconds = time.time() - t0
    trunc = float(np.mean([len(t) >= cfg.max_len for t in tr_ids]))

    weights = torch.tensor(balanced_weights(y_train, n_classes), dtype=torch.float32, device=device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    no_decay = ("bias", "LayerNorm.weight")
    groups = [{"params": [p for n, p in model.named_parameters() if not any(k in n for k in no_decay)],
               "weight_decay": cfg.weight_decay},
              {"params": [p for n, p in model.named_parameters() if any(k in n for k in no_decay)],
               "weight_decay": 0.0}]
    opt = torch.optim.AdamW(groups, lr=cfg.lr)
    steps_per_epoch = math.ceil(len(tr_ids) / (cfg.batch_size * cfg.grad_accum))
    total = steps_per_epoch * cfg.epochs if max_steps is None else min(max_steps, steps_per_epoch * cfg.epochs)
    sched = get_linear_schedule_with_warmup(opt, int(cfg.warmup_ratio * total), total)
    rng = np.random.default_rng(cfg.seed)

    model.to(device)
    hist, best, bad, step = [], None, 0, 0
    step_times, losses, peak_mem = [], [], 0.0
    for epoch in range(1, cfg.epochs + 1):
        model.train()
        order = rng.permutation(len(tr_ids))
        opt.zero_grad(set_to_none=True)
        t_ep = time.time()
        for b, (x, m, y) in enumerate(_batches(tr_ids, y_train, cfg.batch_size, pad_id, order)):
            ts = time.time()
            logits = model(input_ids=x.to(device), attention_mask=m.to(device)).logits
            loss = loss_fn(logits, y.to(device)) / cfg.grad_accum
            loss.backward()
            if (b + 1) % cfg.grad_accum == 0 or (b + 1) * cfg.batch_size >= len(tr_ids):
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad(set_to_none=True)
                step += 1
            if device.type == "mps":
                torch.mps.synchronize()
            step_times.append(time.time() - ts)
            losses.append(float(loss.item()) * cfg.grad_accum)
            if not math.isfinite(losses[-1]):
                raise FloatingPointError(f"Kayıp sonsuz/NaN oldu (adım {step}).")
            mem = device_memory_mb(device) or 0.0
            peak_mem = max(peak_mem, mem)
            if b % 50 == 0:
                log(f"  epoch {epoch} batch {b} kayıp {losses[-1]:.4f} bellek {mem:.0f} MB")
            if max_steps is not None and step >= max_steps:
                break
        es_logits = predict_logits(model, es_ids, device, cfg.eval_batch_size, pad_id)
        sc = scores(es_logits, y_es)
        sc.update(epoch=epoch, seconds=time.time() - t_ep, optimizer_steps=step)
        hist.append(sc)
        log(f"epoch {epoch}: D_ES macro-F1 {sc['macro_f1']:.4f} acc {sc['accuracy']:.4f} loss {sc['log_loss']:.4f}")
        key = (sc["macro_f1"], -sc["log_loss"])
        if best is None or key > best[0]:
            best, bad = (key, epoch), 0
            if save_best is not None:
                save_best(model, es_logits)
        else:
            bad += 1
            if bad > cfg.patience:
                log(f"Erken durdurma: {cfg.patience} epoch iyileşme yok.")
                break
        if max_steps is not None and step >= max_steps:
            break

    return {"config": asdict(cfg), "history": hist, "best_epoch": best[1],
            "tokenize_seconds": tok_seconds, "train_truncated_share": trunc,
            "median_batch_seconds": float(np.median(step_times)), "batches": len(step_times),
            "loss_first_fifth": float(np.mean(losses[:max(1, len(losses) // 5)])),
            "loss_last_fifth": float(np.mean(losses[-max(1, len(losses) // 5):])),
            "peak_device_memory_mb": peak_mem or None, "peak_rss_mb": process_rss_mb()}
