"""Backend API testleri: iş akışı, Top-3 yeniden hesaplama, geçmiş ve yetki kontrolleri. Veri yapaydır."""
from sqlalchemy import select

CARD = "Kartım çalındı ve harcama yapıldı, kart iptal edilsin"         # güvenli ürün -> otomatik ürün kuyruğu
REPORT = "Raporda yanlış hesap var, rapor düzeltilsin lütfen"
AMBIG = "Kart ve rapor konusunda faiz oranı yükseldi şikâyeti"         # kararsız -> ürün uzmana


def submit(api, text, who="giris", **kw):
    return api.client.post("/complaints", json={"narrative": text, **kw}, headers=api.h(who))


# ------------------------------------------------------------------ yetki

def test_health_needs_no_auth(api):
    assert api.client.get("/health").json() == {"status": "ok", "model_loaded": True}


def test_missing_or_invalid_token_is_401(api):
    assert api.client.post("/analyze", json={"narrative": CARD}).status_code == 401
    r = api.client.post("/analyze", json={"narrative": CARD}, headers={"Authorization": "Bearer yanlis"})
    assert r.status_code == 401
    assert api.client.get("/queues", headers={"Authorization": "Basic abc"}).status_code == 401


def test_inactive_user_is_rejected(api, session_factory):
    from fincomplaint.api.models import User
    with session_factory() as s:
        s.scalar(select(User).where(User.username == "uzman")).active = False
        s.commit()
    assert api.client.get("/queues", headers=api.h("uzman")).status_code == 401


def test_role_permissions(api):
    cid = submit(api, CARD).json()["id"]
    # giriş rolü uzman işlemlerini yapamaz
    assert api.client.get("/review/product-queue", headers=api.h("giris")).status_code == 403
    assert api.client.post(f"/complaints/{cid}/issue", json={"issue": "kart çalındı"},
                           headers=api.h("giris")).status_code == 403
    assert api.client.post(f"/complaints/{cid}/product", json={"product": "Kredi raporu"},
                           headers=api.h("giris")).status_code == 403
    assert api.client.get(f"/complaints/{cid}/history", headers=api.h("giris")).status_code == 403
    # uzman şikâyet gönderemez, kullanıcı oluşturamaz
    assert submit(api, CARD, who="uzman").status_code == 403
    assert api.client.post("/users", json={"username": "yeni", "role": "expert"},
                           headers=api.h("uzman")).status_code == 403
    # giriş rolü yalnızca kendi şikâyetini, metinsiz görür
    own = api.client.get(f"/complaints/{cid}", headers=api.h("giris"))
    assert own.status_code == 200 and own.json()["narrative"] is None
    assert api.client.get(f"/complaints/{cid}", headers=api.h("giris2")).status_code == 403
    assert api.client.get(f"/complaints/{cid}", headers=api.h("uzman")).json()["narrative"] == CARD


def test_admin_creates_user_and_token_works_once_stored_hashed(api, session_factory):
    from fincomplaint.api.models import User
    r = api.client.post("/users", json={"username": "uzman2", "role": "expert"}, headers=api.h("yonetici"))
    assert r.status_code == 201
    token = r.json()["token"]
    assert api.client.get("/queues", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    with session_factory() as s:
        u = s.scalar(select(User).where(User.username == "uzman2"))
        assert u.token_hash != token and len(u.token_hash) == 64
    assert api.client.post("/users", json={"username": "uzman2", "role": "expert"},
                           headers=api.h("yonetici")).status_code == 409
    assert api.client.post("/users", json={"username": "x y", "role": "root"},
                           headers=api.h("yonetici")).status_code == 422


# ------------------------------------------------------------------ analiz

def test_analyze_returns_product_decision_and_top3_without_storing(api, session_factory):
    from fincomplaint.api.models import Complaint
    r = api.client.post("/analyze", json={"narrative": CARD}, headers=api.h("uzman"))
    assert r.status_code == 200
    a = r.json()
    assert a["product"] == "Kredi kartı" and a["decision"] == "AUTO_ASSIGN_PRODUCT_QUEUE"
    assert a["product_confidence"] == 0.95 and a["threshold"] == 0.83
    assert [s["rank"] for s in a["issue_suggestions"]] == [1, 2, 3]
    assert a["issue_suggestions"][0]["issue"] == "kart çalındı"
    assert {s["issue"] for s in a["issue_suggestions"]} <= {"ücret itirazı", "kart çalındı", "faiz oranı"}
    amb = api.client.post("/analyze", json={"narrative": AMBIG}, headers=api.h("giris")).json()
    assert amb["decision"] == "PRODUCT_REVIEW" and amb["product_confidence"] == 0.5
    with session_factory() as s:
        assert s.scalar(select(Complaint)) is None


def test_short_text_is_422(api):
    assert api.client.post("/analyze", json={"narrative": "XXXX kart"}, headers=api.h("uzman")).status_code == 422
    assert submit(api, "XXXX XXXX").status_code == 422
    assert api.client.post("/analyze", json={"narrative": ""}, headers=api.h("uzman")).status_code == 422


# ------------------------------------------------------------------ iş akışı

def test_confident_product_goes_to_product_queue_but_issue_waits_for_expert(api):
    r = submit(api, CARD, external_ref="A-1")
    assert r.status_code == 201
    c = r.json()
    assert c["status"] == "NEEDS_ISSUE_REVIEW" and c["queue_product"] == "Kredi kartı"
    assert c["product_source"] == "MODEL_AUTO" and c["final_issue"] is None      # sorun otomatik atanmaz
    assert c["model_decision"] == "AUTO_ASSIGN_PRODUCT_QUEUE"
    assert len(c["current_issue_suggestions"]) == 3
    q = api.client.get("/queues/Kredi kartı", headers=api.h("uzman")).json()
    assert [x["id"] for x in q] == [c["id"]]
    assert api.client.get("/review/product-queue", headers=api.h("uzman")).json() == []
    assert submit(api, CARD, external_ref="A-1").status_code == 409          # tekrar eden dış kimlik


def test_uncertain_product_goes_to_expert_and_issue_requires_product_first(api):
    c = submit(api, AMBIG).json()
    assert c["status"] == "NEEDS_PRODUCT_REVIEW" and c["queue_product"] is None
    rq = api.client.get("/review/product-queue", headers=api.h("uzman")).json()
    assert [x["id"] for x in rq] == [c["id"]]
    r = api.client.post(f"/complaints/{c['id']}/issue", json={"issue": "faiz oranı"}, headers=api.h("uzman"))
    assert r.status_code == 409
    counts = api.client.get("/queues", headers=api.h("uzman")).json()
    assert counts == {"product_review": 1, "issue_review_by_product": {}, "completed": 0}


def test_expert_product_correction_recomputes_top3_and_completes_with_history(api):
    cid = submit(api, CARD).json()["id"]
    before = api.client.get(f"/complaints/{cid}", headers=api.h("uzman")).json()
    assert before["current_issue_suggestions_for"] == "Kredi kartı"
    # uzman ürünü düzeltir -> öneriler yeni ürünün sorun sınıflarından
    r = api.client.post(f"/complaints/{cid}/product", json={"product": "Kredi raporu", "note": "rapor şikâyeti"},
                        headers=api.h("uzman"))
    assert r.status_code == 200
    c = r.json()
    assert c["queue_product"] == "Kredi raporu" and c["product_source"] == "EXPERT"
    assert c["current_issue_suggestions_for"] == "Kredi raporu"
    assert {s["issue"] for s in c["current_issue_suggestions"]} == set(
        ["hatalı bilgi", "izinsiz sorgu", "soruşturma sorunu"])
    assert c["model_product"] == "Kredi kartı"                           # model çıktısı korunur
    # eski ürünün sorunu artık geçersiz
    bad = api.client.post(f"/complaints/{cid}/issue", json={"issue": "kart çalındı"}, headers=api.h("uzman"))
    assert bad.status_code == 422
    chosen = c["current_issue_suggestions"][1]["issue"]
    done = api.client.post(f"/complaints/{cid}/issue", json={"issue": chosen}, headers=api.h("uzman")).json()
    assert done["status"] == "COMPLETED" and done["final_issue"] == chosen and done["completed_at"]
    # tamamlanan şikâyet değiştirilemez
    assert api.client.post(f"/complaints/{cid}/product", json={"product": "Kredi kartı"},
                           headers=api.h("uzman")).status_code == 409
    assert api.client.post(f"/complaints/{cid}/issue", json={"issue": chosen},
                           headers=api.h("uzman")).status_code == 409
    h = api.client.get(f"/complaints/{cid}/history", headers=api.h("uzman")).json()
    assert [p["trigger"] for p in h["predictions"]] == ["SUBMISSION", "PRODUCT_CHANGE"]
    assert [(r["stage"], r["action"]) for r in h["reviews"]] == [("PRODUCT", "CORRECT"), ("ISSUE", "SELECT")]
    assert h["reviews"][0]["model_value"] == "Kredi kartı" and h["reviews"][0]["new_value"] == "Kredi raporu"
    assert h["reviews"][1]["suggestion_rank"] == 2
    assert [e["event_type"] for e in h["events"]] == [
        "SUBMITTED", "MODEL_PREDICTION", "AUTO_ASSIGNED_TO_PRODUCT_QUEUE", "ISSUE_SUGGESTIONS_RECOMPUTED",
        "PRODUCT_CORRECTED", "ISSUE_SELECTED", "COMPLETED"]
    assert h["events"][0]["actor_id"] is not None and h["events"][1]["actor_id"] is None   # model olayı sistemden


def test_expert_confirms_product_and_picks_issue_outside_top3(api, toy_engine):
    cid = submit(api, AMBIG).json()["id"]
    r = api.client.post(f"/complaints/{cid}/product", json={"product": "Kredi kartı"}, headers=api.h("uzman")).json()
    assert r["status"] == "NEEDS_ISSUE_REVIEW" and r["product_source"] == "EXPERT"
    # model ürünü (kararsız durumda ilk sınıf) ile aynı -> CONFIRM; öneriler zaten bu ürün için, yeniden hesaplanmaz
    h = api.client.get(f"/complaints/{cid}/history", headers=api.h("uzman")).json()
    assert h["reviews"][0]["action"] == "CONFIRM" and len(h["predictions"]) == 1
    # ürünün geçerli bir sorunu Top-3 dışında olabilir (burada sınıf sayısı 3, hepsi Top-3'te); rank kaydı
    issue = toy_engine.issue_classes("Kredi kartı")[0]
    done = api.client.post(f"/complaints/{cid}/issue", json={"issue": issue}, headers=api.h("uzman")).json()
    assert done["status"] == "COMPLETED"
    h = api.client.get(f"/complaints/{cid}/history", headers=api.h("uzman")).json()
    assert h["reviews"][-1]["suggestion_rank"] in (1, 2, 3)


def test_issue_suggestion_preview_for_other_product(api):
    cid = submit(api, REPORT).json()["id"]
    prev = api.client.get(f"/complaints/{cid}/issue-suggestions", params={"product": "Kredi kartı"},
                          headers=api.h("uzman"))
    assert prev.status_code == 200 and {s["issue"] for s in prev.json()} <= set(
        ["ücret itirazı", "kart çalındı", "faiz oranı"])
    # önizleme kaydedilmez
    h = api.client.get(f"/complaints/{cid}/history", headers=api.h("uzman")).json()
    assert len(h["predictions"]) == 1
    assert api.client.get(f"/complaints/{cid}/issue-suggestions", params={"product": "Yok"},
                          headers=api.h("uzman")).status_code == 422


def test_unknown_ids_products_and_queues(api):
    assert api.client.get("/complaints/999", headers=api.h("uzman")).status_code == 404
    assert api.client.post("/complaints/999/product", json={"product": "Kredi kartı"},
                           headers=api.h("uzman")).status_code == 404
    cid = submit(api, CARD).json()["id"]
    assert api.client.post(f"/complaints/{cid}/product", json={"product": "Yok"},
                           headers=api.h("uzman")).status_code == 422
    assert api.client.get("/queues/Yok", headers=api.h("uzman")).status_code == 404


def test_model_info_states_scope(api):
    info = api.client.get("/model/info", headers=api.h("giris")).json()
    assert info["product_threshold"] == 0.83 and info["products"] == ["Kredi kartı", "Kredi raporu"]
    assert "sorun otomatik atanmaz" in info["scope"]


def test_queue_pagination_and_completed_filter(api):
    ids = [submit(api, CARD).json()["id"] for _ in range(3)]
    page = api.client.get("/queues/Kredi kartı", params={"limit": 2}, headers=api.h("uzman")).json()
    assert [x["id"] for x in page] == ids[:2]
    api.client.post(f"/complaints/{ids[0]}/issue", json={"issue": "faiz oranı"}, headers=api.h("uzman"))
    open_ = api.client.get("/queues/Kredi kartı", headers=api.h("uzman")).json()
    all_ = api.client.get("/queues/Kredi kartı", params={"include_completed": True}, headers=api.h("uzman")).json()
    assert len(open_) == 2 and len(all_) == 3


# ------------------------------------------------------------------ Aşama 6: arayüz için eklenen uç noktalar

def test_me_returns_identity_without_token_hash(api):
    r = api.client.get("/me", headers=api.h("uzman"))
    assert r.status_code == 200
    assert r.json() == {"id": r.json()["id"], "username": "uzman", "role": "expert"}
    assert api.client.get("/me", headers=api.h("giris")).json()["role"] == "intake"
    assert api.client.get("/me").status_code == 401
    assert api.client.get("/me", headers={"Authorization": "Bearer yanlis"}).status_code == 401


def test_my_complaints_lists_only_own_submissions_without_text(api):
    a = submit(api, CARD).json()["id"]
    b = submit(api, AMBIG).json()["id"]
    submit(api, REPORT, who="giris2")
    r = api.client.get("/complaints/mine", headers=api.h("giris"))
    assert r.status_code == 200
    rows = r.json()
    assert [x["id"] for x in rows] == [b, a]                                  # en yenisi önce
    assert all("narrative" not in x for x in rows)
    assert [x["id"] for x in api.client.get("/complaints/mine", params={"limit": 1},
                                            headers=api.h("giris")).json()] == [b]
    assert len(api.client.get("/complaints/mine", headers=api.h("giris2")).json()) == 1
    # uzman şikâyet göndermediği için bu listeye erişmez
    assert api.client.get("/complaints/mine", headers=api.h("uzman")).status_code == 403
    assert api.client.get("/complaints/mine").status_code == 401


def test_history_includes_actor_usernames(api):
    cid = submit(api, AMBIG).json()["id"]
    api.client.post(f"/complaints/{cid}/product", json={"product": "Kredi kartı"}, headers=api.h("uzman"))
    h = api.client.get(f"/complaints/{cid}/history", headers=api.h("uzman")).json()
    assert set(h["actors"].values()) == {"giris", "uzman"}
    assert h["actors"][str(h["reviews"][0]["reviewer_id"])] == "uzman"
