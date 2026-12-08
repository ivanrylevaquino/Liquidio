from typing import List
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.receipt_image import ReceiptImage


class ReceiptImageRepository:
    """Data access for receipt images and their OCR text (SDD ReceiptImageRepository)."""

    @staticmethod
    def get_by_id(db: Session, receipt_id: int) -> ReceiptImage | None:
        return db.get(ReceiptImage, receipt_id)

    @staticmethod
    def add(db: Session, receipt: ReceiptImage, commit: bool = True) -> ReceiptImage:
        db.add(receipt)
        if commit:
            db.commit()
            db.refresh(receipt)
        else:
            db.flush()
        return receipt

    @staticmethod
    def get_pending_sync(db: Session, limit: int = 50) -> List[ReceiptImage]:
        stmt = (
            select(ReceiptImage)
            .where(ReceiptImage.storage_status == "PENDING_SYNC", ReceiptImage.expense_id.is_not(None))
            .order_by(ReceiptImage.id)
            .limit(limit)
        )
        return list(db.execute(stmt).scalars().all())
