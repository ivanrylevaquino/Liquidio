from decimal import Decimal
from datetime import datetime
from sqlalchemy import ForeignKey, Numeric, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.core.database import Base


class SusResponse(Base):
    """
    One System Usability Scale questionnaire (REQ-406, KPI K15).
    answers_json holds the ten 1-5 Likert answers; score is 0-100.
    """
    __tablename__ = "sus_responses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", name="fk_sus_responses_user_id"), nullable=True, index=True)
    answers_json: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
