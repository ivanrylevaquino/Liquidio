from datetime import datetime
from sqlalchemy import String, ForeignKey, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from typing import TYPE_CHECKING
from backend.app.core.database import Base

if TYPE_CHECKING:
    from backend.app.models.expense import Expense


class ReceiptImage(Base):
    """
    Receipt supporting document (REQ-201, REQ-204).
    A scanned receipt exists before its expense is confirmed, so expense_id is
    nullable until staff confirm the OCR fields. The image is kept locally and,
    in Drive mode, archived to the project's Google Drive folder.
    storage_status: LOCAL (local only), DRIVE (archived to Drive),
    PENDING_SYNC (Drive upload failed; retried later), MISSING (local copy lost
    before it reached Drive, e.g. on a hosted server that restarted).
    """
    __tablename__ = "receipt_images"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    expense_id: Mapped[int | None] = mapped_column(ForeignKey("expenses.id"), nullable=True, index=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", name="fk_receipt_images_project_id"), nullable=True, index=True
    )
    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_receipt_images_uploaded_by_id"), nullable=True
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gdrive_file_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gdrive_view_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    storage_status: Mapped[str] = mapped_column(String(20), default="LOCAL", server_default="LOCAL", nullable=False)
    ocr_raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_engine: Mapped[str | None] = mapped_column(String(30), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    expense: Mapped["Expense | None"] = relationship("Expense", back_populates="receipt_images")
