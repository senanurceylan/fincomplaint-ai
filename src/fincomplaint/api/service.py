"""İş akışı: gönderim, ürün kuyruğuna atama, uzman ürün kararı, Top-3 yeniden hesaplama, uzman sorun seçimi."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .engine import AUTO_ASSIGN, Engine
from .models import (COMPLETED, NEEDS_ISSUE_REVIEW, NEEDS_PRODUCT_REVIEW, Complaint, Event, Prediction, Review,
                     User, utcnow)


class WorkflowError(Exception):
    """İş akışı kuralına aykırı istek (HTTP 409)."""


class ValidationError(Exception):
    """Geçersiz ürün/sorun (HTTP 422)."""


def _event(session: Session, complaint: Complaint, etype: str, actor: User | None = None, **data) -> None:
    session.add(Event(complaint_id=complaint.id, actor_id=actor.id if actor else None, event_type=etype, data=data))


def latest_prediction(c: Complaint) -> Prediction | None:
    return c.predictions[-1] if c.predictions else None


def submission_prediction(c: Complaint) -> Prediction | None:
    return next((p for p in c.predictions if p.trigger == "SUBMISSION"), None)


def submit(session: Session, engine: Engine, user: User, narrative: str, external_ref: str | None) -> Complaint:
    a = engine.analyze(narrative)          # TextTooShortError çağırana gider (HTTP 422)
    auto = a["decision"] == AUTO_ASSIGN
    c = Complaint(external_ref=external_ref, narrative=narrative, submitted_by=user.id,
                  status=NEEDS_ISSUE_REVIEW if auto else NEEDS_PRODUCT_REVIEW,
                  queue_product=a["product"] if auto else None, product_source="MODEL_AUTO" if auto else None)
    session.add(c)
    session.flush()
    session.add(Prediction(complaint_id=c.id, trigger="SUBMISSION", model_version=a["model_version"],
                           product=a["product"], product_confidence=a["product_confidence"],
                           product_alternatives=a["product_alternatives"], threshold=a["threshold"],
                           decision=a["decision"], issue_suggestions_for=a["issue_suggestions_for"],
                           issue_suggestions=a["issue_suggestions"]))
    _event(session, c, "SUBMITTED", user)
    _event(session, c, "MODEL_PREDICTION", None, product=a["product"], confidence=a["product_confidence"],
           threshold=a["threshold"], decision=a["decision"], model_version=a["model_version"])
    if auto:
        _event(session, c, "AUTO_ASSIGNED_TO_PRODUCT_QUEUE", None, queue_product=a["product"])
    else:
        _event(session, c, "SENT_TO_PRODUCT_REVIEW", None)
    session.flush()
    session.refresh(c)
    return c


def _lock(session: Session, complaint_id: int) -> Complaint:
    c = session.scalar(select(Complaint).where(Complaint.id == complaint_id).with_for_update())
    if c is None:
        raise LookupError(complaint_id)
    return c


def decide_product(session: Session, engine: Engine, expert: User, complaint_id: int, product: str,
                   note: str | None) -> Complaint:
    """Uzman ürünü onaylar ya da düzeltir. Ürün değişirse Top-3 sorun önerisi yeni ürüne göre yeniden hesaplanır."""
    if product not in engine.products:
        raise ValidationError(f"bilinmeyen ürün: {product}")
    c = _lock(session, complaint_id)
    if c.status == COMPLETED:
        raise WorkflowError("tamamlanmış şikâyetin ürünü değiştirilemez")
    sub = submission_prediction(c)
    previous = c.queue_product
    model_value = sub.product if sub else None
    changed = product != (previous or model_value)
    action = "CORRECT" if product != model_value else "CONFIRM"
    session.add(Review(complaint_id=c.id, reviewer_id=expert.id, stage="PRODUCT", action=action,
                       model_value=model_value, previous_value=previous, new_value=product, note=note))
    current = latest_prediction(c)
    if current is None or current.issue_suggestions_for != product:
        sugg = engine.suggest_issues(c.narrative, product)
        session.add(Prediction(complaint_id=c.id, trigger="PRODUCT_CHANGE", model_version=engine.version,
                               issue_suggestions_for=product, issue_suggestions=sugg))
        _event(session, c, "ISSUE_SUGGESTIONS_RECOMPUTED", None, product=product,
               suggestions=[s["issue"] for s in sugg])
    _event(session, c, "PRODUCT_CORRECTED" if action == "CORRECT" else "PRODUCT_CONFIRMED", expert,
           model_value=model_value, previous=previous, new=product, changed_from_previous=changed)
    c.queue_product, c.product_source, c.status = product, "EXPERT", NEEDS_ISSUE_REVIEW
    session.flush()
    session.refresh(c)
    return c


def decide_issue(session: Session, engine: Engine, expert: User, complaint_id: int, issue: str,
                 note: str | None) -> Complaint:
    """Uzman nihai sorunu seçer (Top-3 içinden ya da ürünün diğer sorun sınıflarından) ve şikâyeti tamamlar."""
    c = _lock(session, complaint_id)
    if c.status == NEEDS_PRODUCT_REVIEW:
        raise WorkflowError("önce ürün uzman tarafından belirlenmeli")
    if c.status == COMPLETED:
        raise WorkflowError("şikâyet zaten tamamlandı")
    allowed = engine.issue_classes(c.queue_product)
    if issue not in allowed:
        raise ValidationError(f"'{c.queue_product}' ürünü için geçersiz sorun: {issue}")
    pred = latest_prediction(c)
    sugg = pred.issue_suggestions if pred and pred.issue_suggestions_for == c.queue_product else []
    rank = next((s["rank"] for s in sugg if s["issue"] == issue), None)
    top1 = sugg[0]["issue"] if sugg else None
    session.add(Review(complaint_id=c.id, reviewer_id=expert.id, stage="ISSUE", action="SELECT", model_value=top1,
                       previous_value=None, new_value=issue, suggestion_rank=rank, note=note))
    _event(session, c, "ISSUE_SELECTED", expert, issue=issue, suggestion_rank=rank, product=c.queue_product)
    c.final_issue, c.status, c.completed_by, c.completed_at = issue, COMPLETED, expert.id, utcnow()
    _event(session, c, "COMPLETED", expert, product=c.queue_product, issue=issue, product_source=c.product_source)
    session.flush()
    session.refresh(c)
    return c


def queue_counts(session: Session) -> dict:
    rows = session.execute(select(Complaint.status, Complaint.queue_product, func.count())
                           .group_by(Complaint.status, Complaint.queue_product)).all()
    out = {"product_review": 0, "issue_review_by_product": {}, "completed": 0}
    for status, q, n in rows:
        if status == NEEDS_PRODUCT_REVIEW:
            out["product_review"] += n
        elif status == NEEDS_ISSUE_REVIEW:
            out["issue_review_by_product"][q] = n
        else:
            out["completed"] += n
    return out
