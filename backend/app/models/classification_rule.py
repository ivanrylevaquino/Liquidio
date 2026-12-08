from datetime import datetime
from sqlalchemy import String, Boolean, Integer, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.core.database import Base


class ClassificationRule(Base):
    """
    Institutional rule for suggesting funding classification (REQ-301).
    A keyword matched against the vendor, description and line-item category
    maps the expense to DOST_REIMBURSABLE or CITU_COUNTERPART. Lower priority
    numbers are evaluated first, so the engine is deterministic.
    """
    __tablename__ = "classification_rules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    keyword_or_category: Mapped[str] = mapped_column(String(100), nullable=False)
    funding_source: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=100, server_default="100", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=True)
