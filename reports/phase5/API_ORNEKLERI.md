# API örnek istek ve yanıtları

`python scripts/api_demo.py` ile çalışan sunucuya (uvicorn + PostgreSQL 16 + gerçek yerel modeller) gönderilen gerçek istekler. Şikâyet metinleri **elle yazılmış örneklerdir**, CFPB verisinden alınmamıştır. Tokenlar gizlenmiştir. Uzun yanıtlar kısaltılmıştır (`…`).

### Sağlık

`GET /health` (token yok)

Yanıt `200`:
```json
{
  "status": "ok",
  "model_loaded": true
}
```

### Analiz (kaydetmeden)

`POST /analyze` (token: giriş)

İstek:
```json
{
  "narrative": "I am a victim of identity theft. Several accounts and hard inquiries on my credit report are fraudulent and I did not authorize them. Under the FCRA the credit bureaus must block this information. Equifax, Experian and TransUnion have not removed the fraudulent accounts from my credit report."
}
```
Yanıt `200`:
```json
{
  "product": "Kredi raporu",
  "product_confidence": 0.9521,
  "product_alternatives": [
    {
      "product": "Kredi raporu",
      "confidence": 0.9521
    },
    {
      "product": "Borç tahsilatı",
      "confidence": 0.0403
    },
    {
      "product": "Kredi kartı",
      "confidence": 0.0061
    }
  ],
  "threshold": 0.83,
  "decision": "AUTO_ASSIGN_PRODUCT_QUEUE",
  "issue_suggestions_for": "Kredi raporu",
  "issue_suggestions": [
    {
      "rank": 1,
      "issue": "Incorrect information on your report",
      "score": 0.6831
    },
    {
      "rank": 2,
      "issue": "Problem with a company's investigation into an existing problem",
      "score": 0.2432
    },
    {
      "rank": 3,
      "issue": "Improper use of your report",
      "score": 0.0683
    }
  ],
  "model_version": "fc-a26a9e6e-c6d134af",
  "note": "Ürün otomasyonu yalnızca ürün kuyruğuna atamadır. Sorunu her zaman uzman seçer."
}
```

### Gönderim: ürün güveni eşiğin üstünde → yalnızca ürün kuyruğu

`POST /complaints` (token: giriş)

İstek:
```json
{
  "external_ref": "DEMO-1",
  "narrative": "I am a victim of identity theft. Several accounts and hard inquiries on my credit report are fraudulent and I did not authorize them. Under the FCRA the credit bureaus must block this information. Equifax, Experian and TransUnion have not removed the fraudulent accounts from my credit report."
}
```
Yanıt `201`:
```json
{
  "id": 1,
  "status": "NEEDS_ISSUE_REVIEW",
  "queue_product": "Kredi raporu",
  "product_source": "MODEL_AUTO",
  "model_product": "Kredi raporu",
  "model_product_confidence": 0.9521,
  "model_decision": "AUTO_ASSIGN_PRODUCT_QUEUE",
  "current_issue_suggestions_for": "Kredi raporu",
  "current_issue_suggestions": [
    {
      "rank": 1,
      "issue": "Incorrect information on your report",
      "score": 0.6831
    },
    {
      "rank": 2,
      "issue": "Problem with a company's investigation into an existing problem",
      "score": 0.2432
    },
    {
      "rank": 3,
      "issue": "Improper use of your report",
      "score": 0.0683
    }
  ],
  "final_issue": null
}
```

### Gönderim: ürün güveni eşiğin altında → ürün uzmana

`POST /complaints` (token: giriş)

İstek:
```json
{
  "external_ref": "DEMO-2",
  "narrative": "My mortgage servicer misapplied my escrow payment and now says my loan is delinquent. I sent proof of payment but the servicer still reports late payments and charged late fees on my mortgage."
}
```
Yanıt `201`:
```json
{
  "id": 2,
  "status": "NEEDS_PRODUCT_REVIEW",
  "queue_product": null,
  "product_source": null,
  "model_product": "Konut kredisi",
  "model_product_confidence": 0.7936,
  "model_decision": "PRODUCT_REVIEW",
  "current_issue_suggestions_for": "Konut kredisi",
  "current_issue_suggestions": [
    {
      "rank": 1,
      "issue": "Trouble during payment process",
      "score": 0.5565
    },
    {
      "rank": 2,
      "issue": "Loan servicing, payments, escrow account",
      "score": 0.3032
    },
    {
      "rank": 3,
      "issue": "Struggling to pay mortgage",
      "score": 0.0488
    }
  ],
  "final_issue": null
}
```

### Gönderim: belirsiz metin

`POST /complaints` (token: giriş)

İstek:
```json
{
  "external_ref": "DEMO-3",
  "narrative": "The company keeps charging me and nobody answers my calls. I want my money back and an explanation of these fees."
}
```
Yanıt `201`:
```json
{
  "id": 3,
  "status": "NEEDS_PRODUCT_REVIEW",
  "queue_product": null,
  "product_source": null,
  "model_product": "Banka hesabı",
  "model_product_confidence": 0.5685,
  "model_decision": "PRODUCT_REVIEW",
  "current_issue_suggestions_for": "Banka hesabı",
  "current_issue_suggestions": [
    {
      "rank": 1,
      "issue": "Problem with a lender or other company charging your account",
      "score": 0.3302
    },
    {
      "rank": 2,
      "issue": "Managing an account",
      "score": 0.2189
    },
    {
      "rank": 3,
      "issue": "Closing an account",
      "score": 0.1192
    }
  ],
  "final_issue": null
}
```

### Kuyruk sayıları

`GET /queues` (token: uzman)

Yanıt `200`:
```json
{
  "product_review": 2,
  "issue_review_by_product": {
    "Kredi raporu": 1
  },
  "completed": 0
}
```

### Ürünü belirlenmemiş şikâyette sorun seçimi reddedilir

`POST /complaints/3/issue` (token: uzman)

İstek:
```json
{
  "issue": "Hatalı sorun"
}
```
Yanıt `409`:
```json
{
  "detail": "önce ürün uzman tarafından belirlenmeli"
}
```

### Uzman ürün inceleme kuyruğu

`GET /review/product-queue` (token: uzman)

Yanıt `200`:
```json
[
  {
    "id": 2,
    "external_ref": "DEMO-2",
    "status": "NEEDS_PRODUCT_REVIEW",
    "queue_product": null,
    "product_source": null,
    "final_issue": null,
    "created_at": "2026-10-31T14:48:51.858341Z",
    "updated_at": "2026-10-31T14:48:51.858348Z"
  },
  {
    "id": 3,
    "external_ref": "DEMO-3",
    "status": "NEEDS_PRODUCT_REVIEW",
    "queue_product": null,
    "product_source": null,
    "final_issue": null,
    "created_at": "2026-10-31T14:48:51.879698Z",
    "updated_at": "2026-10-31T14:48:51.879705Z"
  }
]
```

### Ürün kuyruğu (Kredi raporu)

`GET /queues/Kredi raporu` (token: uzman)

Yanıt `200`:
```json
[
  {
    "id": 1,
    "external_ref": "DEMO-1",
    "status": "NEEDS_ISSUE_REVIEW",
    "queue_product": "Kredi raporu",
    "product_source": "MODEL_AUTO",
    "final_issue": null,
    "created_at": "2026-10-31T14:48:51.835781Z",
    "updated_at": "2026-10-31T14:48:51.835789Z"
  }
]
```

### Uzman ürünü onaylar

`POST /complaints/2/product` (token: uzman)

İstek:
```json
{
  "product": "Konut kredisi",
  "note": "escrow sorunu"
}
```
Yanıt `200`:
```json
{
  "id": 2,
  "status": "NEEDS_ISSUE_REVIEW",
  "queue_product": "Konut kredisi",
  "product_source": "EXPERT",
  "model_product": "Konut kredisi",
  "model_product_confidence": 0.7936,
  "model_decision": "PRODUCT_REVIEW",
  "current_issue_suggestions_for": "Konut kredisi",
  "current_issue_suggestions": [
    {
      "rank": 1,
      "issue": "Trouble during payment process",
      "score": 0.5565
    },
    {
      "rank": 2,
      "issue": "Loan servicing, payments, escrow account",
      "score": 0.3032
    },
    {
      "rank": 3,
      "issue": "Struggling to pay mortgage",
      "score": 0.0488
    }
  ],
  "final_issue": null
}
```

### Önizleme: başka ürün için Top-3 (kaydedilmez)

`GET /complaints/3/issue-suggestions` `{'product': 'Kredi kartı'}` (token: uzman)

Yanıt `200`:
```json
[
  {
    "rank": 1,
    "issue": "Diğer",
    "score": 0.14
  },
  {
    "rank": 2,
    "issue": "Fees or interest",
    "score": 0.1396
  },
  {
    "rank": 3,
    "issue": "Problem with a purchase shown on your statement",
    "score": 0.133
  }
]
```

### Uzman ürünü düzeltir → Top-3 yeni ürüne göre yeniden hesaplanır

`POST /complaints/3/product` (token: uzman)

İstek:
```json
{
  "product": "Kredi kartı",
  "note": "kart ücretleri"
}
```
Yanıt `200`:
```json
{
  "id": 3,
  "status": "NEEDS_ISSUE_REVIEW",
  "queue_product": "Kredi kartı",
  "product_source": "EXPERT",
  "model_product": "Banka hesabı",
  "model_product_confidence": 0.5685,
  "model_decision": "PRODUCT_REVIEW",
  "current_issue_suggestions_for": "Kredi kartı",
  "current_issue_suggestions": [
    {
      "rank": 1,
      "issue": "Diğer",
      "score": 0.14
    },
    {
      "rank": 2,
      "issue": "Fees or interest",
      "score": 0.1396
    },
    {
      "rank": 3,
      "issue": "Problem with a purchase shown on your statement",
      "score": 0.133
    }
  ],
  "final_issue": null
}
```

### Uzman sorunu Top-3'ten seçer ve onaylar

`POST /complaints/1/issue` (token: uzman)

İstek:
```json
{
  "issue": "Incorrect information on your report"
}
```
Yanıt `200`:
```json
{
  "id": 1,
  "status": "COMPLETED",
  "queue_product": "Kredi raporu",
  "product_source": "MODEL_AUTO",
  "model_product": "Kredi raporu",
  "model_product_confidence": 0.9521,
  "model_decision": "AUTO_ASSIGN_PRODUCT_QUEUE",
  "current_issue_suggestions_for": "Kredi raporu",
  "current_issue_suggestions": [
    {
      "rank": 1,
      "issue": "Incorrect information on your report",
      "score": 0.6831
    },
    {
      "rank": 2,
      "issue": "Problem with a company's investigation into an existing problem",
      "score": 0.2432
    },
    {
      "rank": 3,
      "issue": "Improper use of your report",
      "score": 0.0683
    }
  ],
  "final_issue": "Incorrect information on your report"
}
```

### Karar ve düzeltme geçmişi

`GET /complaints/3/history` (token: uzman)

Yanıt `200`:
```json
{
  "complaint_id": 3,
  "predictions": [
    {
      "id": 3,
      "trigger": "SUBMISSION",
      "model_version": "fc-a26a9e6e-c6d134af",
      "product": "Banka hesabı",
      "product_confidence": 0.5685,
      "product_alternatives": [
        {
          "product": "Banka hesabı",
          "confidence": 0.5685
        },
        {
          "product": "Para transferi",
          "confidence": 0.1767
        },
        {
          "product": "Konut kredisi",
          "confidence": 0.0868
        }
      ],
      "threshold": 0.83,
      "decision": "PRODUCT_REVIEW",
      "issue_suggestions_for": "Banka hesabı",
      "issue_suggestions": [
        {
          "rank": 1,
          "issue": "Problem with a lender or other company charging your account",
          "score": 0.3302
        },
        {
          "rank": 2,
          "issue": "Managing an account",
          "score": 0.2189
        },
        {
          "rank": 3,
          "issue": "Closing an account",
          "score": 0.1192
        }
      ],
      "created_at": "2026-10-31T14:48:51.882751Z"
    },
    {
      "id": 4,
      "trigger": "PRODUCT_CHANGE",
      "model_version": "fc-a26a9e6e-c6d134af",
      "product": null,
      "product_confidence": null,
      "product_alternatives": null,
      "threshold": null,
      "decision": null,
      "issue_suggestions_for": "Kredi kartı",
      "issue_suggestions": [
        {
          "rank": 1,
          "issue": "Diğer",
          "score": 0.14
        },
        {
          "rank": 2,
          "issue": "Fees or interest",
          "score": 0.1396
        },
        {
          "rank": 3,
          "issue": "Problem with a purchase shown on your statement",
          "score": 0.133
        }
      ],
      "created_at": "2026-10-31T14:48:51.961566Z"
    }
  ],
  "reviews": [
    {
      "id": 2,
      "reviewer_id": 2,
      "stage": "PRODUCT",
      "action": "CORRECT",
      "model_value": "Banka hesabı",
      "previous_value": null,
      "new_value": "Kredi kartı",
      "suggestion_rank": null,
      "note": "kart ücretleri",
      "created_at": "2026-10-31T14:48:51.962894Z"
    }
  ],
  "events": [
    {
      "id": 7,
      "actor_id": 1,
      "event_type": "SUBMITTED",
      "data": {},
      "created_at": "2026-10-31T14:48:51.881376Z"
    },
    {
      "id": 8,
      "actor_id": null,
      "event_type": "MODEL_PREDICTION",
      "data": {
        "product": "Banka hesabı",
        "decision": "PRODUCT_REVIEW",
        "threshold": 0.83,
        "confidence": 0.5685,
        "model_version": "fc-a26a9e6e-c6d134af"
      },
      "created_at": "2026-10-31T14:48:51.881381Z"
    },
    {
      "id": 9,
      "actor_id": null,
      "event_type": "SENT_TO_PRODUCT_REVIEW",
      "data": {},
      "created_at": "2026-10-31T14:48:51.881382Z"
    },
    {
      "id": 11,
      "actor_id": null,
      "event_type": "ISSUE_SUGGESTIONS_RECOMPUTED",
      "data": {
        "product": "Kredi kartı",
        "suggestions": [
          "Diğer",
          "Fees or interest",
          "Problem with a purchase shown on your statement"
        ]
      },
      "created_at": "2026-10-31T14:48:51.960444Z"
    },
    {
      "id": 12,
      "actor_id": 2,
      "event_type": "PRODUCT_CORRECTED",
      "data": {
        "new": "Kredi kartı",
        "previous": null,
        "model_value": "Banka hesabı",
        "changed_from_previous": true
      },
      "created_at": "2026-10-31T14:48:51.960448Z"
    }
  ]
}
```

### Yetki: giriş rolü uzman işlemi yapamaz

`POST /complaints/2/issue` (token: giriş)

İstek:
```json
{
  "issue": "x"
}
```
Yanıt `403`:
```json
{
  "detail": "bu işlem için rol gerekli: expert, admin"
}
```

### Yetki: token yok

`GET /queues` (token yok)

Yanıt `401`:
```json
{
  "detail": "Bearer token gerekli"
}
```

### Yetki: giriş rolü metni göremez

`GET /complaints/1` (token: giriş)

Yanıt `200`:
```json
{
  "id": 1,
  "status": "COMPLETED",
  "narrative": null
}
```
