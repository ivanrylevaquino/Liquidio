from typing import List
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.classification_rule import ClassificationRule


class ClassificationRuleRepository:
    """Data access for funding classification rules (REQ-301)."""

    @staticmethod
    def get_by_id(db: Session, rule_id: int) -> ClassificationRule | None:
        return db.get(ClassificationRule, rule_id)

    @staticmethod
    def get_all(db: Session, include_inactive: bool = True) -> List[ClassificationRule]:
        stmt = select(ClassificationRule)
        if not include_inactive:
            stmt = stmt.where(ClassificationRule.is_active == True)
        stmt = stmt.order_by(ClassificationRule.priority, ClassificationRule.id)
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def create(db: Session, rule: ClassificationRule) -> ClassificationRule:
        db.add(rule)
        db.commit()
        db.refresh(rule)
        return rule

    @staticmethod
    def update(db: Session, rule: ClassificationRule) -> ClassificationRule:
        db.commit()
        db.refresh(rule)
        return rule
