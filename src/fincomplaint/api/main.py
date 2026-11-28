"""FastAPI uygulaması.

Ortam değişkenleri:
- FINCOMPLAINT_DATABASE_URL  örn. postgresql+psycopg://fincomplaint:...@localhost:5432/fincomplaint
- FINCOMPLAINT_MODEL_DIR     varsayılan models (scripts/export_models.py çıktısı)

Çalıştır: uvicorn fincomplaint.api.main:app   (PYTHONPATH=src)
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from . import service
from .db import create_user, hash_token, init_db, make_session_factory
from .engine import Engine, TextTooShortError, load_engine
from .models import COMPLETED, NEEDS_ISSUE_REVIEW, NEEDS_PRODUCT_REVIEW, Complaint, User
from .schemas import (AnalysisOut, ComplaintIn, ComplaintOut, ComplaintSummary, HistoryOut, IssueDecisionIn,
                      IssueSuggestion, MeOut, NarrativeIn, ProductDecisionIn, QueueCounts, UserCreatedOut, UserIn)


def _session(request: Request) -> Iterator[Session]:
    factory: sessionmaker = request.app.state.session_factory
    with factory() as s:
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise


def _engine(request: Request) -> Engine:
    return request.app.state.engine


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(_session)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bearer token gerekli",
                            headers={"WWW-Authenticate": "Bearer"})
    user = db.scalar(select(User).where(User.token_hash == hash_token(authorization[7:].strip())))
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "geçersiz ya da pasif token",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def require(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"bu işlem için rol gerekli: {', '.join(roles)}")
        return user
    return dep


INTAKE = require("intake", "admin")
EXPERT = require("expert", "admin")
ADMIN = require("admin")
ANY = require("intake", "expert", "admin")


def _get(db: Session, cid: int) -> Complaint:
    c = db.get(Complaint, cid)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "şikâyet bulunamadı")
    return c


def _out(c: Complaint, with_text: bool) -> ComplaintOut:
    sub, cur = service.submission_prediction(c), service.latest_prediction(c)
    return ComplaintOut(
        **ComplaintSummary.model_validate(c).model_dump(),
        narrative=c.narrative if with_text else None,
        model_product=sub.product if sub else None, model_product_confidence=sub.product_confidence if sub else None,
        model_decision=sub.decision if sub else None,
        current_issue_suggestions_for=cur.issue_suggestions_for if cur else None,
        current_issue_suggestions=[IssueSuggestion(**s) for s in cur.issue_suggestions] if cur else [],
        completed_by=c.completed_by, completed_at=c.completed_at)


def create_app(session_factory: sessionmaker | None = None, engine: Engine | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "session_factory", None) is None:
            app.state.session_factory = make_session_factory(os.environ["FINCOMPLAINT_DATABASE_URL"])
            init_db(app.state.session_factory)
        if getattr(app.state, "engine", None) is None:
            app.state.engine = load_engine(os.environ.get("FINCOMPLAINT_MODEL_DIR", "models"))
        yield

    app = FastAPI(title="FinComplaint AI", version="0.5.0", lifespan=lifespan,
                  description="Kademeli, insan denetimli şikâyet yönlendirme. Ürün güvenilirse yalnızca ürün "
                              "kuyruğuna otomatik atanır; sorunu her zaman uzman seçer (model Top-3 önerir).")
    app.state.session_factory, app.state.engine = session_factory, engine

    @app.get("/health")
    def health(request: Request):
        return {"status": "ok", "model_loaded": request.app.state.engine is not None}

    @app.get("/me", response_model=MeOut)
    def me(user: User = Depends(ANY)):
        """Tokenın sahibi ve rolü. Arayüz yalnızca görünümü buna göre seçer; yetki her uç noktada ayrıca denetlenir."""
        return user

    @app.get("/model/info")
    def model_info(eng: Engine = Depends(_engine), _: User = Depends(ANY)):
        return {"model_version": eng.version, "product_threshold": eng.threshold, "products": eng.products,
                "issue_classes": {p: eng.issue_classes(p) for p in eng.products},
                "product_policy": "isotonic, Aşama 2-3 baseline; eşik yalnızca 2021 doğrulamasında seçildi",
                "scope": "Eşik ve %5 hedefi yalnızca ürün hatası içindir; sorun otomatik atanmaz."}

    @app.post("/analyze", response_model=AnalysisOut)
    def analyze(body: NarrativeIn, eng: Engine = Depends(_engine), _: User = Depends(ANY)):
        """Kaydetmeden analiz: ürün tahmini, güven kararı ve Top-3 sorun önerisi."""
        try:
            return eng.analyze(body.narrative)
        except TextTooShortError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e

    @app.post("/complaints", response_model=ComplaintOut, status_code=201)
    def submit(body: ComplaintIn, db: Session = Depends(_session), eng: Engine = Depends(_engine),
               user: User = Depends(INTAKE)):
        if body.external_ref and db.scalar(select(Complaint.id).where(Complaint.external_ref == body.external_ref)):
            raise HTTPException(status.HTTP_409_CONFLICT, "external_ref zaten kayıtlı")
        try:
            c = service.submit(db, eng, user, body.narrative, body.external_ref)
        except TextTooShortError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
        return _out(c, with_text=False)

    @app.get("/complaints/mine", response_model=list[ComplaintSummary])
    def my_complaints(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                      db: Session = Depends(_session), user: User = Depends(INTAKE)):
        """Kullanıcının kendi gönderdiği şikâyetlerin durumu (metin ve uzman geçmişi yok), en yenisi önce."""
        q = (select(Complaint).where(Complaint.submitted_by == user.id)
             .order_by(Complaint.created_at.desc(), Complaint.id.desc()).limit(limit).offset(offset))
        return list(db.scalars(q))

    @app.get("/complaints/{cid}", response_model=ComplaintOut)
    def get_complaint(cid: int, db: Session = Depends(_session), user: User = Depends(ANY)):
        c = _get(db, cid)
        if user.role == "intake" and c.submitted_by != user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "yalnızca kendi gönderdiğiniz şikâyet")
        return _out(c, with_text=user.role in ("expert", "admin"))

    @app.get("/complaints/{cid}/history", response_model=HistoryOut)
    def history(cid: int, db: Session = Depends(_session), _: User = Depends(EXPERT)):
        c = _get(db, cid)
        ids = {r.reviewer_id for r in c.reviews} | {e.actor_id for e in c.events if e.actor_id is not None}
        actors = {u.id: u.username for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
        return HistoryOut(complaint_id=c.id, predictions=c.predictions, reviews=c.reviews, events=c.events,
                          actors=actors)

    @app.get("/complaints/{cid}/issue-suggestions", response_model=list[IssueSuggestion])
    def issue_suggestions(cid: int, product: str | None = None, db: Session = Depends(_session),
                          eng: Engine = Depends(_engine), _: User = Depends(EXPERT)):
        """Önizleme: herhangi bir ürün için Top-3 (kaydedilmez). Ürün verilmezse şikâyetin güncel ürünü."""
        c = _get(db, cid)
        p = product or c.queue_product or service.submission_prediction(c).product
        if p not in eng.products:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"bilinmeyen ürün: {p}")
        return eng.suggest_issues(c.narrative, p)

    @app.post("/complaints/{cid}/product", response_model=ComplaintOut)
    def decide_product(cid: int, body: ProductDecisionIn, db: Session = Depends(_session),
                       eng: Engine = Depends(_engine), user: User = Depends(EXPERT)):
        _get(db, cid)
        try:
            c = service.decide_product(db, eng, user, cid, body.product, body.note)
        except service.ValidationError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
        except service.WorkflowError as e:
            raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
        return _out(c, with_text=True)

    @app.post("/complaints/{cid}/issue", response_model=ComplaintOut)
    def decide_issue(cid: int, body: IssueDecisionIn, db: Session = Depends(_session),
                     eng: Engine = Depends(_engine), user: User = Depends(EXPERT)):
        _get(db, cid)
        try:
            c = service.decide_issue(db, eng, user, cid, body.issue, body.note)
        except service.ValidationError as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
        except service.WorkflowError as e:
            raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
        return _out(c, with_text=True)

    def _list(db: Session, *where, limit: int, offset: int):
        q = select(Complaint).where(*where).order_by(Complaint.created_at, Complaint.id).limit(limit).offset(offset)
        return list(db.scalars(q))

    @app.get("/review/product-queue", response_model=list[ComplaintSummary])
    def product_review_queue(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                             db: Session = Depends(_session), _: User = Depends(EXPERT)):
        """Ürün güveni eşiğin altında kalan, ürünü uzmanın belirleyeceği şikâyetler."""
        return _list(db, Complaint.status == NEEDS_PRODUCT_REVIEW, limit=limit, offset=offset)

    @app.get("/queues", response_model=QueueCounts)
    def queues(db: Session = Depends(_session), _: User = Depends(EXPERT)):
        return service.queue_counts(db)

    @app.get("/queues/{product}", response_model=list[ComplaintSummary])
    def product_queue(product: str, include_completed: bool = False, limit: int = Query(50, ge=1, le=500),
                      offset: int = Query(0, ge=0), db: Session = Depends(_session), eng: Engine = Depends(_engine),
                      _: User = Depends(EXPERT)):
        """Ürün kuyruğu: sorun seçimi bekleyen (isteğe bağlı tamamlanmış) şikâyetler."""
        if product not in eng.products:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "bilinmeyen ürün kuyruğu")
        sts = (NEEDS_ISSUE_REVIEW, COMPLETED) if include_completed else (NEEDS_ISSUE_REVIEW,)
        return _list(db, Complaint.queue_product == product, Complaint.status.in_(sts), limit=limit, offset=offset)

    @app.post("/users", response_model=UserCreatedOut, status_code=201)
    def add_user(body: UserIn, db: Session = Depends(_session), _: User = Depends(ADMIN)):
        try:
            u, token = create_user(db, body.username, body.role)
        except ValueError as e:
            raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
        return UserCreatedOut(id=u.id, username=u.username, role=u.role, token=token)

    return app


app = create_app()
