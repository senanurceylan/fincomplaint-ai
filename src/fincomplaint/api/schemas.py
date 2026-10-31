"""API istek/yanıt şemaları."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class NarrativeIn(BaseModel):
    narrative: str = Field(min_length=1, max_length=50_000, description="Ham şikâyet metni")


class ComplaintIn(NarrativeIn):
    external_ref: str | None = Field(default=None, max_length=64)


class IssueSuggestion(BaseModel):
    rank: int
    issue: str
    score: float = Field(description="Sıralama skoru; kalibre edilmiş olasılık değildir")


class ProductAlt(BaseModel):
    product: str
    confidence: float


class AnalysisOut(BaseModel):
    product: str
    product_confidence: float = Field(description="Isotonic kalibre ürün güveni")
    product_alternatives: list[ProductAlt]
    threshold: float
    decision: str = Field(description="AUTO_ASSIGN_PRODUCT_QUEUE ya da PRODUCT_REVIEW; yalnızca ürün için")
    issue_suggestions_for: str
    issue_suggestions: list[IssueSuggestion]
    model_version: str
    note: str = "Ürün otomasyonu yalnızca ürün kuyruğuna atamadır. Sorunu her zaman uzman seçer."


class ProductDecisionIn(BaseModel):
    product: str
    note: str | None = Field(default=None, max_length=2000)


class IssueDecisionIn(BaseModel):
    issue: str
    note: str | None = Field(default=None, max_length=2000)


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    trigger: str
    model_version: str
    product: str | None
    product_confidence: float | None
    product_alternatives: list | None
    threshold: float | None
    decision: str | None
    issue_suggestions_for: str
    issue_suggestions: list
    created_at: datetime


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reviewer_id: int
    stage: str
    action: str
    model_value: str | None
    previous_value: str | None
    new_value: str
    suggestion_rank: int | None
    note: str | None
    created_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    actor_id: int | None
    event_type: str
    data: dict
    created_at: datetime


class ComplaintSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    external_ref: str | None
    status: str
    queue_product: str | None
    product_source: str | None
    final_issue: str | None
    created_at: datetime
    updated_at: datetime


class ComplaintOut(ComplaintSummary):
    narrative: str | None = None
    model_product: str | None = None
    model_product_confidence: float | None = None
    model_decision: str | None = None
    current_issue_suggestions_for: str | None = None
    current_issue_suggestions: list[IssueSuggestion] = []
    completed_by: int | None = None
    completed_at: datetime | None = None


class HistoryOut(BaseModel):
    complaint_id: int
    predictions: list[PredictionOut]
    reviews: list[ReviewOut]
    events: list[EventOut]
    actors: dict[int, str] = Field(default_factory=dict,
                                   description="Geçmişte geçen kullanıcı kimliği -> kullanıcı adı (yalnızca expert/admin)")


class MeOut(BaseModel):
    """Oturumdaki kullanıcı. Arayüz rol bazlı görünüm için kullanır; yetki kararı her uç noktada backend'dedir."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    role: str


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    role: str = Field(pattern="^(intake|expert|admin)$")


class UserCreatedOut(BaseModel):
    id: int
    username: str
    role: str
    token: str = Field(description="Yalnızca bir kez gösterilir")


class QueueCounts(BaseModel):
    product_review: int
    issue_review_by_product: dict[str, int]
    completed: int
