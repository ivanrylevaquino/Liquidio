import json
import logging
import os
from typing import Dict, List, Tuple

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.adapters.storage_adapter import (
    LocalStorageAdapter,
    StorageError,
    get_archive_adapter,
    get_storage_adapter,
)
from backend.app.core.config import settings
from backend.app.models.expense import Expense
from backend.app.models.receipt_image import ReceiptImage
from backend.app.models.user import User
from backend.app.ocr.engines import OcrUnavailableError, extract_pdf_text, get_ocr_engine, load_image
from backend.app.ocr.receipt_parser import FIELDS, is_low_confidence, parse_receipt_text
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.repositories.receipt_image_repository import ReceiptImageRepository
from backend.app.schemas.expense import ReceiptImageRead
from backend.app.schemas.receipt import ExtractedField, ReceiptScanResponse, SyncResult, SystemCapabilities
from backend.app.services.expense_validation_service import infer_payor_type

logger = logging.getLogger("liquidio.receipts")

# Magic numbers of accepted uploads (UC-2.1: PNG / JPEG / PDF; WEBP from phone browsers)
SIGNATURES: List[Tuple[bytes, str, str]] = [
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"BM", "image/bmp", ".bmp"),
    (b"II*\x00", "image/tiff", ".tif"),
    (b"MM\x00*", "image/tiff", ".tif"),
]


def sniff_type(data: bytes) -> Tuple[str, str] | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", ".webp"
    for magic, mime, ext in SIGNATURES:
        if data.startswith(magic):
            return mime, ext
    return None


def receipt_to_read(receipt: ReceiptImage) -> ReceiptImageRead:
    return ReceiptImageRead.model_validate(receipt)


class ReceiptService:
    """
    UC-2.1 receipt upload + OCR, UC-2.4 archival to Google Drive.
    OCR and Drive are both optional: without them the receipt is still kept
    locally and staff type the fields (REQ-205).
    """

    @staticmethod
    def capabilities() -> SystemCapabilities:
        engine = get_ocr_engine()
        return SystemCapabilities(
            ocr_engine=engine.name,
            ocr_available=engine.available(),
            storage_mode=settings.STORAGE_MODE,
            drive_configured=settings.drive_configured,
            ai_narrative="gemini" if settings.GEMINI_API_KEY else "template",
            max_upload_mb=settings.MAX_UPLOAD_MB,
        )

    @staticmethod
    def _validate_upload(data: bytes) -> Tuple[str, str]:
        if not data:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is empty.")
        if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File is larger than {settings.MAX_UPLOAD_MB} MB.",
            )
        sniffed = sniff_type(data)
        if not sniffed:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail="Unsupported file type. Upload a JPEG, PNG, WEBP or PDF receipt.",
            )
        if sniffed[0].startswith("image/"):
            try:
                load_image(data)
            except Exception:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The image file could not be read.")
        return sniffed

    @staticmethod
    def _run_ocr(data: bytes, mime: str) -> Dict:
        """Returns text, engine name, timing and messages. Never raises (REQ-205)."""
        if mime == "application/pdf":
            text = extract_pdf_text(data)
            if text:
                return {"text": text, "engine": "pdf-text", "available": True, "elapsed_ms": None, "mean": None, "messages": []}
            return {
                "text": "", "engine": "none", "available": False, "elapsed_ms": None, "mean": None,
                "messages": ["This PDF has no text layer; please type the receipt fields."],
            }

        engine = get_ocr_engine()
        if not engine.available():
            return {
                "text": "", "engine": "none", "available": False, "elapsed_ms": None, "mean": None,
                "messages": ["OCR is not installed on this server; the receipt is saved and the fields can be typed manually."],
            }
        try:
            result = engine.extract_text(load_image(data))
            return {
                "text": result.text, "engine": result.engine, "available": True,
                "elapsed_ms": result.elapsed_ms, "mean": result.mean_confidence, "messages": [],
            }
        except (OcrUnavailableError, Exception) as exc:  # any OCR failure falls back to manual entry
            logger.warning("OCR failed: %r", exc)
            return {
                "text": "", "engine": engine.name, "available": False, "elapsed_ms": None, "mean": None,
                "messages": ["OCR could not read this image; please type the receipt fields manually."],
            }

    @staticmethod
    def scan(
        db: Session,
        project_id: int,
        data: bytes,
        filename: str,
        acting_user: User,
        client_ip: str | None = None,
    ) -> ReceiptScanResponse:
        project = ProjectRepository.get_by_id(db, project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project with ID {project_id} not found.")
        mime, ext = ReceiptService._validate_upload(data)
        base = os.path.splitext(os.path.basename(filename or "receipt"))[0][:80] or "receipt"
        safe_name = f"{base}{ext}"

        stored = get_storage_adapter().save_file(data, safe_name, folder=project.project_code, content_type=mime)
        ocr = ReceiptService._run_ocr(data, mime)
        fields = parse_receipt_text(ocr["text"]) if ocr["text"] else {f: {"value": None, "confidence": "NONE"} for f in FIELDS}
        low = bool(ocr["available"]) and is_low_confidence(fields)
        messages = list(ocr["messages"])
        if ocr["available"] and low:
            messages.append("OCR confidence low; please manually inspect fields.")

        receipt = ReceiptImage(
            expense_id=None,
            project_id=project.id,
            uploaded_by_id=acting_user.id,
            file_name=stored["file_name"],
            content_type=mime,
            local_path=stored["local_path"],
            storage_status="LOCAL",
            ocr_raw_text=ocr["text"] or None,
            ocr_fields_json=json.dumps(fields),
            ocr_engine=ocr["engine"],
        )
        ReceiptImageRepository.add(db, receipt, commit=False)
        ActivityLogRepository.insert(
            db=db,
            action_type="RECEIPT_SCANNED",
            entity_name="receipt_images",
            entity_id=receipt.id,
            user_id=acting_user.id,
            details={
                "project_id": project.id,
                "file_name": receipt.file_name,
                "content_type": mime,
                "ocr_engine": ocr["engine"],
                "ocr_available": ocr["available"],
                "ocr_elapsed_ms": ocr["elapsed_ms"],
                "fields_found": sorted(k for k, v in fields.items() if v.get("value") not in (None, "")),
                "low_confidence": low,
            },
            ip_address=client_ip,
            commit=False,
        )
        db.commit()
        db.refresh(receipt)

        # Hosted servers (Render) lose their disk on restart: in Drive mode the image is
        # archived right away instead of waiting for the expense to be confirmed.
        if settings.STORAGE_MODE == "drive":
            notice = ReceiptService.archive(db, receipt, project.project_code, acting_user.id)
            if notice and receipt.storage_status != "DRIVE":
                messages.append(notice)
            db.refresh(receipt)

        payor_value = fields.get("payor_name", {}).get("value")
        payor_found = fields.get("payor_name", {}).get("confidence") != "NONE"
        return ReceiptScanResponse(
            receipt=receipt_to_read(receipt),
            ocr_available=ocr["available"],
            ocr_engine=ocr["engine"],
            ocr_elapsed_ms=ocr["elapsed_ms"],
            ocr_mean_confidence=ocr["mean"],
            low_confidence=low,
            fields={k: ExtractedField(value=v.get("value"), confidence=v.get("confidence", "NONE")) for k, v in fields.items()},
            inferred_payor_type=infer_payor_type(payor_value, "BLANK") if payor_found else None,
            raw_text=ocr["text"] or None,
            messages=messages,
        )

    @staticmethod
    def get_receipt(db: Session, receipt_id: int) -> ReceiptImage:
        receipt = ReceiptImageRepository.get_by_id(db, receipt_id)
        if not receipt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Receipt with ID {receipt_id} not found.")
        return receipt

    @staticmethod
    def get_file_bytes(receipt: ReceiptImage) -> bytes:
        if receipt.local_path:
            try:
                return LocalStorageAdapter().get_file(receipt.local_path)
            except (FileNotFoundError, StorageError):
                pass
        if receipt.gdrive_file_id:
            try:
                adapter = get_archive_adapter()
                if adapter is not None:
                    return adapter.get_file(receipt.gdrive_file_id)
            except (StorageError, httpx.HTTPError) as exc:
                logger.warning("Drive download failed: %s", exc)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The receipt file is no longer available.")

    @staticmethod
    def archive(db: Session, receipt: ReceiptImage, project_code: str, acting_user_id: int | None) -> str | None:
        """
        UC-2.4: copy the confirmed receipt to Google Drive. On failure the image
        stays local with status PENDING_SYNC (alt flow 1a). Returns a notice for the user.
        """
        try:
            adapter = get_archive_adapter()
        except StorageError as exc:
            receipt.storage_status = "PENDING_SYNC"
            db.commit()
            return f"Receipt kept locally; Google Drive is not configured ({exc})."
        if adapter is None:
            return None
        if receipt.storage_status == "DRIVE" and receipt.gdrive_file_id:
            return None  # already archived (e.g. at scan time)
        try:
            data = LocalStorageAdapter().get_file(receipt.local_path) if receipt.local_path else None
        except (FileNotFoundError, StorageError):
            data = None
        if data is None:
            # The local copy vanished before it reached Drive (server restarted): nothing left to upload
            receipt.storage_status = "MISSING"
            ActivityLogRepository.insert(
                db=db,
                action_type="RECEIPT_ARCHIVE_FAILED",
                entity_name="receipt_images",
                entity_id=receipt.id,
                user_id=acting_user_id,
                details={"error": "local copy missing before upload"},
                commit=False,
            )
            db.commit()
            return "The receipt image was lost before it reached Google Drive; please attach the photo again."
        try:
            meta = adapter.save_file(data, receipt.file_name, folder=project_code, content_type=receipt.content_type)
        except (StorageError, httpx.HTTPError, OSError) as exc:
            receipt.storage_status = "PENDING_SYNC"
            ActivityLogRepository.insert(
                db=db,
                action_type="RECEIPT_ARCHIVE_FAILED",
                entity_name="receipt_images",
                entity_id=receipt.id,
                user_id=acting_user_id,
                details={"error": str(exc)[:300]},
                commit=False,
            )
            db.commit()
            return "Google Drive upload failed; the receipt is kept locally and will be retried."
        receipt.gdrive_file_id = meta["gdrive_file_id"]
        receipt.gdrive_view_url = meta["gdrive_view_url"]
        receipt.storage_status = "DRIVE"
        ActivityLogRepository.insert(
            db=db,
            action_type="RECEIPT_ARCHIVED",
            entity_name="receipt_images",
            entity_id=receipt.id,
            user_id=acting_user_id,
            details={"gdrive_file_id": receipt.gdrive_file_id, "expense_id": receipt.expense_id},
            commit=False,
        )
        db.commit()
        return "Receipt archived to Google Drive."

    @staticmethod
    def sync_pending(db: Session, acting_user: User | None, limit: int = 50) -> SyncResult:
        """Retry Drive uploads that failed earlier (UC-2.4 alt flow 1a)."""
        pending = ReceiptImageRepository.get_pending_sync(db, limit=limit)
        archived = 0
        messages: List[str] = []
        for receipt in pending:
            expense = db.get(Expense, receipt.expense_id) if receipt.expense_id else None
            project = ProjectRepository.get_by_id(db, receipt.project_id or (expense.project_id if expense else 0))
            notice = ReceiptService.archive(db, receipt, project.project_code if project else "unassigned",
                                            acting_user.id if acting_user else None)
            if receipt.storage_status == "DRIVE":
                archived += 1
            elif notice:
                messages.append(f"Receipt #{receipt.id}: {notice}")
        remaining = len(ReceiptImageRepository.get_pending_sync(db, limit=1000))
        return SyncResult(attempted=len(pending), archived=archived, still_pending=remaining, messages=messages)
