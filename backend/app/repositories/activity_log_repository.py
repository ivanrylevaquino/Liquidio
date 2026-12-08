import json
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import select, desc, func, or_
from typing import List, Dict, Any, Tuple
from backend.app.models.activity_log import ActivityLog

class ActivityLogRepository:
    """
    Append-only repository for the tamper-resistant activity_logs audit trail.
    Exposes insert and read methods ONLY (no update, no delete).
    Never stores or returns passwords or password hashes.
    """
    @staticmethod
    def insert(
        db: Session,
        action_type: str,
        entity_name: str,
        entity_id: int | None = None,
        user_id: int | None = None,
        details: Dict[str, Any] | None = None,
        ip_address: str | None = None,
        commit: bool = True
    ) -> ActivityLog:
        """
        Appends an immutable audit log record.
        Sensitive credentials (e.g. passwords, hashes) are strictly excluded from details.
        When commit=False, flushes without committing so callers can manage a single transaction.
        """
        # Ensure details dictionary never contains sensitive password fields
        sanitized_details = {}
        if details:
            for k, v in details.items():
                if "password" not in k.lower() and "hash" not in k.lower() and "secret" not in k.lower():
                    sanitized_details[k] = v

        log_entry = ActivityLog(
            user_id=user_id,
            action_type=action_type,
            entity_name=entity_name,
            entity_id=entity_id,
            details_json=json.dumps(sanitized_details),
            ip_address=ip_address
        )
        db.add(log_entry)
        if commit:
            db.commit()
            db.refresh(log_entry)
        else:
            db.flush()
        return log_entry

    @staticmethod
    def get_all(db: Session, skip: int = 0, limit: int = 100) -> List[ActivityLog]:
        """Read activity logs ordered chronologically descending."""
        stmt = select(ActivityLog).order_by(desc(ActivityLog.timestamp)).offset(skip).limit(limit)
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_by_user_id(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[ActivityLog]:
        """Read activity logs associated with a specific user."""
        stmt = (
            select(ActivityLog)
            .where(ActivityLog.user_id == user_id)
            .order_by(desc(ActivityLog.timestamp))
            .offset(skip)
            .limit(limit)
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_by_entity(db: Session, entity_name: str, entity_id: int | None = None, limit: int = 100) -> List[ActivityLog]:
        """Read activity logs associated with a specific entity."""
        stmt = select(ActivityLog).where(ActivityLog.entity_name == entity_name)
        if entity_id is not None:
            stmt = stmt.where(ActivityLog.entity_id == entity_id)
        stmt = stmt.order_by(desc(ActivityLog.timestamp)).limit(limit)
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def search(
        db: Session,
        action_type: str | None = None,
        entity_name: str | None = None,
        entity_id: int | None = None,
        user_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        text: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[ActivityLog], int]:
        """Filtered, paginated read of the audit trail for the activity log viewer (REQ-403)."""
        conditions = []
        if action_type:
            conditions.append(ActivityLog.action_type == action_type)
        if entity_name:
            conditions.append(ActivityLog.entity_name == entity_name)
        if entity_id is not None:
            conditions.append(ActivityLog.entity_id == entity_id)
        if user_id is not None:
            conditions.append(ActivityLog.user_id == user_id)
        if date_from is not None:
            conditions.append(ActivityLog.timestamp >= date_from)
        if date_to is not None:
            conditions.append(ActivityLog.timestamp <= date_to)
        if text:
            like = f"%{text.strip()}%"
            conditions.append(or_(ActivityLog.details_json.ilike(like), ActivityLog.action_type.ilike(like)))

        count_stmt = select(func.count(ActivityLog.id)).where(*conditions)
        total = db.execute(count_stmt).scalar() or 0
        stmt = (
            select(ActivityLog)
            .where(*conditions)
            .order_by(desc(ActivityLog.timestamp), desc(ActivityLog.id))
            .offset(skip)
            .limit(limit)
        )
        return list(db.execute(stmt).scalars().all()), total

    @staticmethod
    def distinct_action_types(db: Session) -> List[str]:
        stmt = select(ActivityLog.action_type).distinct().order_by(ActivityLog.action_type)
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_by_actions(db: Session, action_types: List[str]) -> List[ActivityLog]:
        """All entries of the given action types, oldest first (used for KPI timing)."""
        stmt = (
            select(ActivityLog)
            .where(ActivityLog.action_type.in_(action_types))
            .order_by(ActivityLog.timestamp, ActivityLog.id)
        )
        return list(db.execute(stmt).scalars().all())
