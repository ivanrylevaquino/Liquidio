from decimal import Decimal
from datetime import datetime
from sqlalchemy import String, ForeignKey, Numeric, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.core.database import Base


class EvaluationBaseline(Base):
    """
    Timed-simulation results entered by the team (SDD §4.6, Table 4.3; REQ-406): minutes per
    phase in the old (As-Is) and new (To-Be) workflow, plus As-Is baselines for K1 and K2.
    One row per key; the evaluation screen compares them with what the system measures.
    """
    __tablename__ = "evaluation_baselines"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    as_is_minutes: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    to_be_minutes: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_evaluation_baselines_updated_by_id"), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
