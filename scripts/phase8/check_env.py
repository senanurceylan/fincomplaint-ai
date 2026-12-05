"""Aşama 8 adım 8.0: MacBook Air M2 uyumluluk denetimi (eğitim yok, veri gerekmez, ~2–5 dk).

Denetler:
1. Python, işletim sistemi, işlemci, toplam RAM, boş disk.
2. Temel sistem paketlerinin requirements-lock.txt ile aynı kalması (scikit-learn, numpy, pandas, scipy...).
3. requirements-phase8.txt paketleri (torch, transformers, tokenizers) ve sürümleri.
4. PyTorch MPS: derlenmiş mi, kullanılabilir mi, CPU ile aynı sonucu veriyor mu.
5. DistilBERT indirme (Hugging Face) ve commit kimliği; aynı ağırlıklarla CPU ve MPS logit farkı.
6. Bellek/hız: max_len 256 ve 512, batch 8/16/32 için bir ileri+geri adımı (OOM yakalanır).

Çalıştır: python scripts/phase8/check_env.py
Çıktı:    reports/phase8/pilot/env_check.json
Bulutta kod yolunu denemek için (indirme yok, rastgele küçük model): --smoke
"""
import argparse
import json
import platform
import re
import shutil
import sys
import time
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, device_memory_mb, pick_device  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--model", default="distilbert-base-uncased")
parser.add_argument("--device", default="auto")
parser.add_argument("--smoke", action="store_true", help="indirme yok; rastgele küçük model (yalnızca kod yolu)")
parser.add_argument("--out", default="reports/phase8/pilot/env_check.json")
args = parser.parse_args()

res, problems = {}, []


def lock_pins(path):
    pins = {}
    for line in Path(path).read_text().splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;#]+)", line.strip())
        if m:
            pins[m.group(1).lower().replace("_", "-")] = m.group(2)
    return pins


def installed(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


# 1. Sistem
total_ram = None
try:
    import os
    total_ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
except (ValueError, OSError, AttributeError):
    pass
res["sistem"] = {"python": platform.python_version(), "os": platform.platform(), "machine": platform.machine(),
                 "processor": platform.processor(), "ram_gb": round(total_ram, 1) if total_ram else None,
                 "bos_disk_gb": round(shutil.disk_usage(ROOT).free / 2**30, 1)}
if res["sistem"]["bos_disk_gb"] < 10:
    problems.append("Boş disk 10 GB'tan az (checkpoint'ler ve önbellek için ~6–8 GB gerekir).")

# 2–3. Paket sürümleri
base = lock_pins(ROOT / "requirements-lock.txt")
p8 = lock_pins(ROOT / "requirements-phase8.txt")
mism = {}
for name, want in {**base, **p8}.items():
    have = installed(name)
    if have != want:
        mism[name] = {"beklenen": want, "kurulu": have}
res["paketler"] = {"lock_ve_phase8_toplam": len(base) + len(p8), "uyusmayan": mism}
for core in ("scikit-learn", "numpy", "pandas", "scipy", "torch", "transformers", "tokenizers"):
    if core in mism:
        problems.append(f"{core} sürümü beklenenden farklı: {mism[core]}")

# 4. MPS
import torch  # noqa: E402

dev = pick_device(args.device)
res["torch"] = {"version": torch.__version__, "mps_built": torch.backends.mps.is_built(),
                "mps_available": torch.backends.mps.is_available(), "secilen_cihaz": str(dev)}
if sys.platform == "darwin" and not res["torch"]["mps_available"]:
    problems.append("MPS kullanılamıyor: macOS 14+ ve arm64 Python gerekir (platform.machine() 'arm64' olmalı).")
g = torch.Generator().manual_seed(0)
a, b = torch.randn(512, 512, generator=g), torch.randn(512, 512, generator=g)
ref = a @ b
got = (a.to(dev) @ b.to(dev)).cpu()
res["torch"]["matmul_max_fark"] = float((ref - got).abs().max())
if res["torch"]["matmul_max_fark"] > 1e-2:
    problems.append(f"{dev} matris çarpımı CPU'dan çok farklı ({res['torch']['matmul_max_fark']:.2e}).")

# 5. Model
from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DistilBertConfig,  # noqa: E402
                          DistilBertForSequenceClassification)

t0 = time.time()
if args.smoke:
    from smoke import tiny_tokenizer
    tok = tiny_tokenizer()
    cfg = DistilBertConfig(vocab_size=tok.vocab_size, dim=64, hidden_dim=128, n_layers=2, n_heads=2, num_labels=9,
                           max_position_embeddings=512)
    torch.manual_seed(0)
    model = DistilBertForSequenceClassification(cfg)
    commit = "smoke-random"
else:
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForSequenceClassification.from_pretrained(args.model, num_labels=9)
    commit = getattr(model.config, "_commit_hash", None)
res["model"] = {"ad": args.model, "hf_commit": commit, "yukleme_saniye": round(time.time() - t0, 1),
                "parametre_milyon": round(sum(p.numel() for p in model.parameters()) / 1e6, 1)}

text = ["my mortgage servicer misapplied my escrow payment and reported me late"] * 4
enc = tok(text, return_tensors="pt", padding=True)
model.eval()
with torch.no_grad():
    l_cpu = model(**enc).logits
    model.to(dev)
    l_dev = model(**{k: v.to(dev) for k, v in enc.items()}).logits.cpu()
res["model"]["cpu_cihaz_logit_max_fark"] = float((l_cpu - l_dev).abs().max())
if res["model"]["cpu_cihaz_logit_max_fark"] > 1e-3:
    problems.append(f"CPU ve {dev} logitleri farklı ({res['model']['cpu_cihaz_logit_max_fark']:.2e}).")

# 6. Bellek ve hız: tek ileri+geri adımı
model.train()
opt = torch.optim.AdamW(model.parameters(), lr=1e-5)
bench = []
for L in (256, 512):
    for bs in (8, 16, 32):
        lo, hi = (1000, 2000) if not args.smoke else (5, tok.vocab_size)
        x = torch.randint(lo, hi, (bs, L), device=dev)
        y = torch.randint(0, 9, (bs,), device=dev)
        row = {"max_len": L, "batch": bs}
        try:
            times = []
            for _ in range(3):
                t = time.time()
                out = model(input_ids=x, labels=y)
                out.loss.backward()
                opt.step()
                opt.zero_grad(set_to_none=True)
                if dev.type == "mps":
                    torch.mps.synchronize()
                times.append(time.time() - t)
            row.update(ok=True, saniye_adim=round(min(times[1:]), 3), cihaz_bellek_mb=device_memory_mb(dev))
            row["ornek_saniye"] = round(bs / row["saniye_adim"], 1)
        except RuntimeError as e:  # MPS bellek yetmezliği
            row.update(ok=False, hata=str(e).splitlines()[0][:200])
        finally:
            if dev.type == "mps":
                torch.mps.empty_cache()
        bench.append(row)
        print(row)
res["bellek_hiz"] = bench
if not any(r["ok"] and r["max_len"] == 256 and r["batch"] >= 16 for r in bench):
    problems.append("max_len 256'da batch 16 çalışmadı; pilotta batch 8 + grad_accum 4 kullanılmalı.")

res["sorunlar"] = problems
res["sonuc"] = "UYUMLU" if not problems else "SORUN VAR"
out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: res[k] for k in ("sistem", "torch", "model")}, ensure_ascii=False, indent=1))
print("Uyuşmayan paketler:", mism or "yok")
print("SONUÇ:", res["sonuc"])
for p in problems:
    print("-", p)
print(f"Ayrıntı: {out}")
