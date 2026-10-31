"""PostgreSQL veri modelleri (SQLAlchemy 2). Testler aynı modelleri SQLite üzerinde de çalıştırabilir.

İş akışı durumları:
- NEEDS_PRODUCT_REVIEW : ürün güveni eşiğin altında; ürünü uzman belirleyecek (uzman ürün inceleme kuyruğu).
- NEEDS_ISSUE_REVIEW   : ürün belli (model ataması ya da uzman); şikâyet o ürünün kuyruğunda, sorunu uzman seçecek.
- COMPLETED            : uzman sorunu seçti ve onayladı. Sorun hiçbir zaman otomatik atanmaz.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NEEDS_PRODUCT_REVIEW = "NEEDS_PRODUCT_REVIEW"
NEEDS_ISSUE_REVIEW = "NEEDS_ISSUE_REVIEW"
COMPLETED = "COMPLETED"
STATUSES = (NEEDS_PRODUCT_REVIEW, NEEDS_ISSUE_REVIEW, COMPLETED)
ROLES = ("intake", "expert", "admin")

JsonType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _in(col: str, values) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ROLES), name="ck_users_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)     # SHA256; düz token saklanmaz
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint(_in("status", STATUSES), name="ck_complaints_status"),
        CheckConstraint("product_source IS NULL OR product_source IN ('MODEL_AUTO', 'EXPERT')",
                        name="ck_complaints_product_source"),
        Index("ix_complaints_status_queue", "status", "queue_product", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    narrative: Mapped[str] = mapped_column(Text)          # ham metin yalnızca yerel veritabanında
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(32))
    # Güncel ürün: model otomatik atadıysa MODEL_AUTO, uzman belirlediyse EXPERT; inceleme bekliyorsa NULL
    queue_product: Mapped[str | None] = mapped_column(String(64), nullable=True)
    product_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    final_issue: Mapped[str | None] = mapped_column(String(255), nullable=True)
    completed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    predictions: Mapped[list["Prediction"]] = relationship(back_populates="complaint", order_by="Prediction.id")
    reviews: Mapped[list["Review"]] = relationship(back_populates="complaint", order_by="Review.id")
    events: Mapped[list["Event"]] = relationship(back_populates="complaint", order_by="Event.id")


class Prediction(Base):
    """Her model çıktısının değişmez kaydı (gönderimde ve uzman ürünü değiştirdiğinde)."""
    __tablename__ = "predictions"
    __table_args__ = (CheckConstraint("trigger IN ('SUBMISSION', 'PRODUCT_CHANGE')", name="ck_predictions_trigger"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(16))
    model_version: Mapped[str] = mapped_column(String(64))
    product: Mapped[str | None] = mapped_column(String(64), nullable=True)          # yalnızca SUBMISSION
    product_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    product_alternatives: Mapped[list | None] = mapped_column(JsonType, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issue_suggestions_for: Mapped[str] = mapped_column(String(64))
    issue_suggestions: Mapped[list] = mapped_column(JsonType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    complaint: Mapped[Complaint] = relationship(back_populates="predictions")


class Review(Base):
    """Uzman kararı: ürün onayı/düzeltmesi ya da sorun seçimi."""
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("stage IN ('PRODUCT', 'ISSUE')", name="ck_reviews_stage"),
        CheckConstraint("action IN ('CONFIRM', 'CORRECT', 'SELECT')", name="ck_reviews_action"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    stage: Mapped[str] = mapped_column(String(8))
    action: Mapped[str] = mapped_column(String(8))
    model_value: Mapped[str | None] = mapped_column(String(255), nullable=True)   # modelin önerdiği (Top-1)
    previous_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    new_value: Mapped[str] = mapped_column(String(255))
    suggestion_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)  # seçilen sorun Top-3'te kaçıncı
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    complaint: Mapped[Complaint] = relationship(back_populates="reviews")


class Event(Base):
    """Karar ve düzeltme geçmişi (yalnızca eklenir, güncellenmez)."""
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)   # NULL = sistem/model
    event_type: Mapped[str] = mapped_column(String(48))
    data: Mapped[dict] = mapped_column(JsonType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    complaint: Mapped[Complaint] = relationship(back_populates="events")
