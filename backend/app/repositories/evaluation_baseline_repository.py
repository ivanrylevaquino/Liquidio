from typing import List
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.evaluation_baseline import EvaluationBaseline


class EvaluationBaselineRepository:
    """Data access for the timed-simulation baselines (SDD Table 4.3)."""

    @staticmethod
    def get_all(db: Session) -> List[EvaluationBaseline]:
        return list(db.execute(select(EvaluationBaseline).order_by(EvaluationBaseline.id)).scalars().all())

    @staticmethod
    def get_by_key(db: Session, key: str) -> EvaluationBaseline | None:
        return db.execute(select(EvaluationBaseline).where(EvaluationBaseline.key == key)).scalar_one_or_none()

    @staticmethod
    def add(db: Session, row: EvaluationBaseline) -> EvaluationBaseline:
        db.add(row)
        db.flush()
        return row
