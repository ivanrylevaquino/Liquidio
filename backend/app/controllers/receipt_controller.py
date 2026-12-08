from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import (
    get_current_user,
    require_roles,
    client_ip_of,
    ROLE_ADMIN,
    ROLE_ENCODER,
)
from backend.app.models.user import User
from backend.app.schemas.expense import ReceiptImageRead
from backend.app.schemas.receipt import ReceiptScanResponse, SyncResult, SystemCapabilities
from backend.app.services.receipt_service import ReceiptService, receipt_to_read

router = APIRouter(tags=["Receipts"])


@router.get("/api/system/capabilities", response_model=SystemCapabilities)
def capabilities(current_user: User = Depends(get_current_user)):
    """Which optional services are active (OCR engine, Drive, AI narrative), so the UI can fall back (REQ-205)."""
    return ReceiptService.capabilities()


@router.post("/api/receipts/scan", response_model=ReceiptScanResponse, status_code=201)
@router.post("/api/receipts/ocr", response_model=ReceiptScanResponse, status_code=201, include_in_schema=False)
async def scan_receipt(
    request: Request,
    project_id: int = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(ROLE_ENCODER, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """
    UC-2.1: Upload or photograph a receipt. The image is stored, preprocessed and read
    by OCR; vendor, TIN, address, date, payor, total and OR number are extracted with a
    confidence label for the review form. Without an OCR engine the receipt is still
    saved and the fields are left for manual entry.
    """
    data = await file.read()
    return ReceiptService.scan(db, project_id, data, file.filename or "receipt", current_user, client_ip_of(request))


@router.get("/api/receipts/{receipt_id}", response_model=ReceiptImageRead)
def get_receipt(receipt_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Receipt metadata, including the Google Drive file ID and link when archived."""
    return receipt_to_read(ReceiptService.get_receipt(db, receipt_id))


@router.get("/api/receipts/{receipt_id}/file")
def get_receipt_file(receipt_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the receipt image for the side-by-side review and approval screens."""
    receipt = ReceiptService.get_receipt(db, receipt_id)
    data = ReceiptService.get_file_bytes(receipt)
    return Response(
        content=data,
        media_type=receipt.content_type or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/api/receipts/sync", response_model=SyncResult)
def sync_pending_receipts(
    current_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Retry Google Drive uploads that failed earlier (UC-2.4 alt flow 1a)."""
    return ReceiptService.sync_pending(db, current_user)
