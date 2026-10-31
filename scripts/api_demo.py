"""Çalışan API'ye gerçek HTTP istekleri gönderip örnek istek/yanıtları Markdown'a yazar.

Metinler ELLE YAZILMIŞ örneklerdir; gerçek müşteri şikâyeti değildir. Model ve eşik gerçektir (models/).

Ön koşul: API çalışıyor (uvicorn fincomplaint.api.main:app), boş bir veritabanı ve iki kullanıcı:
  FC_INTAKE_TOKEN=... FC_EXPERT_TOKEN=... python scripts/api_demo.py --base http://localhost:8000
Çıktı: reports/phase5/API_ORNEKLERI.md
"""
import argparse
import json
import os
from pathlib import Path

import requests

parser = argparse.ArgumentParser()
parser.add_argument("--base", default="http://localhost:8000")
parser.add_argument("--out", default="reports/phase5/API_ORNEKLERI.md")
args = parser.parse_args()
TI, TE = os.environ["FC_INTAKE_TOKEN"], os.environ["FC_EXPERT_TOKEN"]
lines = ["# API örnek istek ve yanıtları", "",
         "`python scripts/api_demo.py` ile çalışan sunucuya (uvicorn + PostgreSQL 16 + gerçek yerel modeller) gönderilen "
         "gerçek istekler. Şikâyet metinleri **elle yazılmış örneklerdir**, CFPB verisinden alınmamıştır. "
         "Tokenlar gizlenmiştir. Uzun yanıtlar kısaltılmıştır (`…`).", ""]


def call(title, method, path, token, body=None, params=None, keep=None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.request(method, args.base + path, headers=h, json=body, params=params, timeout=60)
    data = r.json() if r.content else None
    shown = data
    if keep and isinstance(data, dict):
        shown = {k: data[k] for k in keep if k in data}
    lines.extend([f"### {title}", "", f"`{method} {path}`" + (f" `{params}`" if params else "") +
                  (f" (token: {'giriş' if token == TI else 'uzman'})" if token else " (token yok)"), ""])
    if body:
        lines.extend(["İstek:", "```json", json.dumps(body, ensure_ascii=False, indent=2), "```"])
    lines.extend([f"Yanıt `{r.status_code}`:", "```json", json.dumps(shown, ensure_ascii=False, indent=2), "```", ""])
    return r.status_code, data


VIEW = ["id", "status", "queue_product", "product_source", "model_product", "model_product_confidence",
        "model_decision", "current_issue_suggestions_for", "current_issue_suggestions", "final_issue"]
ID_THEFT = ("I am a victim of identity theft. Several accounts and hard inquiries on my credit report are fraudulent "
            "and I did not authorize them. Under the FCRA the credit bureaus must block this information. Equifax, "
            "Experian and TransUnion have not removed the fraudulent accounts from my credit report.")
MORTGAGE = ("My mortgage servicer misapplied my escrow payment and now says my loan is delinquent. I sent proof of "
            "payment but the servicer still reports late payments and charged late fees on my mortgage.")
FEES = ("The company keeps charging me and nobody answers my calls. I want my money back and an explanation of "
        "these fees.")

call("Sağlık", "GET", "/health", None)
call("Analiz (kaydetmeden)", "POST", "/analyze", TI, {"narrative": ID_THEFT})
_, c1 = call("Gönderim: ürün güveni eşiğin üstünde → yalnızca ürün kuyruğu", "POST", "/complaints", TI,
             {"external_ref": "DEMO-1", "narrative": ID_THEFT}, keep=VIEW)
_, c2 = call("Gönderim: ürün güveni eşiğin altında → ürün uzmana", "POST", "/complaints", TI,
             {"external_ref": "DEMO-2", "narrative": MORTGAGE}, keep=VIEW)
_, c3 = call("Gönderim: belirsiz metin", "POST", "/complaints", TI,
             {"external_ref": "DEMO-3", "narrative": FEES}, keep=VIEW)
call("Kuyruk sayıları", "GET", "/queues", TE)
call("Ürünü belirlenmemiş şikâyette sorun seçimi reddedilir", "POST", f"/complaints/{c3['id']}/issue", TE,
     {"issue": "Hatalı sorun"})
call("Uzman ürün inceleme kuyruğu", "GET", "/review/product-queue", TE)
call("Ürün kuyruğu (Kredi raporu)", "GET", "/queues/Kredi raporu", TE)
call("Uzman ürünü onaylar", "POST", f"/complaints/{c2['id']}/product", TE,
     {"product": "Konut kredisi", "note": "escrow sorunu"}, keep=VIEW)
call("Önizleme: başka ürün için Top-3 (kaydedilmez)", "GET", f"/complaints/{c3['id']}/issue-suggestions", TE,
     params={"product": "Kredi kartı"})
call("Uzman ürünü düzeltir → Top-3 yeni ürüne göre yeniden hesaplanır", "POST", f"/complaints/{c3['id']}/product",
     TE, {"product": "Kredi kartı", "note": "kart ücretleri"}, keep=VIEW)
sugg = c1["current_issue_suggestions"]
call("Uzman sorunu Top-3'ten seçer ve onaylar", "POST", f"/complaints/{c1['id']}/issue", TE,
     {"issue": sugg[0]["issue"]}, keep=VIEW)
call("Karar ve düzeltme geçmişi", "GET", f"/complaints/{c3['id']}/history", TE)
call("Yetki: giriş rolü uzman işlemi yapamaz", "POST", f"/complaints/{c2['id']}/issue", TI, {"issue": "x"})
call("Yetki: token yok", "GET", "/queues", None)
call("Yetki: giriş rolü metni göremez", "GET", f"/complaints/{c1['id']}", TI, keep=["id", "status", "narrative"])
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
Path(args.out).write_text("\n".join(lines))
print(f"{args.out} yazıldı ({len(lines)} satır)")
