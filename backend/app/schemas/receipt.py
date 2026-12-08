from typing import Dict, List
from pydantic import BaseModel, Field

from backend.app.schemas.expense import ReceiptImageRead


class ExtractedField(BaseModel):
    value: str | None = None
    confidence: str = "NONE"  # HIGH, MEDIUM, LOW, NONE


class ReceiptScanResponse(BaseModel):
    """Result of uploading a receipt and running OCR (UC-2.1)."""
    receipt: ReceiptImageRead
    ocr_available: bool
    ocr_engine: str
    ocr_elapsed_ms: int | None = None
    ocr_mean_confidence: float | None = None
    low_confidence: bool = False
    fields: Dict[str, ExtractedField] = Field(default_factory=dict)
    inferred_payor_type: str | None = None
    raw_text: str | None = None
    messages: List[str] = Field(default_factory=list)


class SyncResult(BaseModel):
    attempted: int
    archived: int
    still_pending: int
    messages: List[str] = Field(default_factory=list)


class SystemCapabilities(BaseModel):
    ocr_engine: str
    ocr_available: bool
    storage_mode: str
    drive_configured: bool
    ai_narrative: str  # "gemini" or "template"
    max_upload_mb: int
