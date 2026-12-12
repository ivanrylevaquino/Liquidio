"""REQ-201/202 OCR capture + review, REQ-204 Google Drive archival, REQ-205 manual fallback."""
import io
import json

import httpx
from PIL import Image

from backend.app.adapters.storage_adapter import GoogleDriveStorageAdapter
from backend.app.core.config import settings
from backend.app.ocr.engines import OcrEngine, OcrResult
from backend.app.ocr.receipt_parser import parse_receipt_text
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.services import receipt_service

RECEIPT_TEXT = """JOLLIBEE FOODS CORPORATION
123 Colon St., Brgy. Sto. Nino, Cebu City 6000
VAT REG TIN: 000-388-474-00123
OFFICIAL RECEIPT
OR No.: 0045678
Date: 03/15/2026 12:31 PM
Sold to: Cebu Institute of Technology - University
Total Sales (VAT Inclusive)  303.00
CASH 500.00
CHANGE 197.00
BIR Accr No. 080-123456789-000123 Date Issued: 01/05/2020
"""


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (400, 600), "white").save(buf, format="PNG")
    return buf.getvalue()


class FakeEngine(OcrEngine):
    name = "fake"

    def __init__(self, text=RECEIPT_TEXT, fail=False):
        self.text, self.fail = text, fail

    def available(self):
        return True

    def extract_text(self, img):
        if self.fail:
            raise RuntimeError("engine crashed")
        return OcrResult(text=self.text, engine=self.name, mean_confidence=0.93, elapsed_ms=12)


def scan(client, headers, project_id, data=None, name="receipt.png"):
    return client.post("/api/receipts/scan", headers=headers, data={"project_id": str(project_id)},
                       files={"file": (name, data or png_bytes(), "image/png")})


# ----------------------------------------------------------------- parser
def test_parser_extracts_philippine_receipt_fields():
    f = parse_receipt_text(RECEIPT_TEXT)
    assert f["vendor_name"]["value"] == "JOLLIBEE FOODS CORPORATION"
    assert f["vendor_tin"] == {"value": "000-388-474-00123", "confidence": "HIGH"}
    assert f["expense_date"] == {"value": "2026-03-15", "confidence": "HIGH"}  # not the BIR 'Date Issued'
    assert f["total_amount"] == {"value": "303.00", "confidence": "HIGH"}      # not CASH/CHANGE
    assert f["or_number"]["value"] == "0045678"
    assert f["payor_name"]["value"].startswith("Cebu Institute of Technology")
    assert "Cebu City" in f["vendor_address"]["value"]


def test_parser_handles_invoice_layout_and_blank_payor():
    text = """SALES INVOICE
ACE HARDWARE PHILIPPINES INC.
SM City Cebu, North Reclamation Area, Cebu City
NON-VAT REG TIN 123 456 789 000
Invoice No. SI-2026-00881
Mar 3, 2026
Customer Name: ______________
AMOUNT DUE
PHP 1,250.50"""
    f = parse_receipt_text(text)
    assert f["vendor_name"]["value"] == "ACE HARDWARE PHILIPPINES INC"
    assert f["vendor_tin"]["value"] == "123-456-789-000"
    assert f["or_number"]["value"] == "SI-2026-00881"
    assert f["expense_date"]["value"] == "2026-03-03"
    assert f["total_amount"]["value"] == "1250.50"  # value on the line after its label
    assert f["payor_name"] == {"value": "", "confidence": "MEDIUM"}


# ------------------------------------------------------------- scan + confirm
def test_scan_without_ocr_engine_still_stores_receipt(client, login, project_setup, db_session):
    enc, _ = login("enc1", "ENCODER")
    admin, _ = login("admin1")
    project, _ = project_setup(admin)
    res = scan(client, enc, project["id"])
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["ocr_available"] is False
    assert any("manually" in m for m in data["messages"])
    assert all(v["value"] is None for v in data["fields"].values())
    rid = data["receipt"]["id"]
    img = client.get(f"/api/receipts/{rid}/file", headers=enc)
    assert img.status_code == 200 and img.content.startswith(b"\x89PNG")
    assert ActivityLogRepository.get_by_entity(db_session, "receipt_images", rid)[0].action_type == "RECEIPT_SCANNED"


def test_scan_rejects_non_images(client, login, project_setup):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, _ = project_setup(admin)
    res = scan(client, enc, project["id"], data=b"MZ\x90\x00 not an image", name="evil.exe")
    assert res.status_code == 415


def test_ocr_failure_falls_back_to_manual(client, login, project_setup, monkeypatch):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, _ = project_setup(admin)
    monkeypatch.setattr(receipt_service, "get_ocr_engine", lambda: FakeEngine(fail=True))
    data = scan(client, enc, project["id"]).json()
    assert data["ocr_available"] is False and data["receipt"]["id"]


def test_scan_prefills_and_confirm_logs_corrections(client, login, project_setup, payload, monkeypatch, db_session):
    enc, enc_user = login("enc1", "ENCODER")
    admin, _ = login("admin1")
    project, (a, _b) = project_setup(admin)
    monkeypatch.setattr(receipt_service, "get_ocr_engine", lambda: FakeEngine())

    started = client.post("/api/kpi/events", headers=enc, json={"event_type": "ENCODING_STARTED", "project_id": project["id"]})
    assert started.status_code == 201
    data = scan(client, enc, project["id"]).json()
    assert data["ocr_available"] is True and data["ocr_engine"] == "fake"
    assert data["fields"]["total_amount"]["value"] == "303.00"
    assert data["inferred_payor_type"] == "INSTITUTION"

    f = {k: v["value"] for k, v in data["fields"].items()}
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "330.00"}],
                   "330.00",  # staff corrected the amount
                   expense_date=f["expense_date"], vendor_name=f["vendor_name"], vendor_tin=f["vendor_tin"],
                   vendor_address=f["vendor_address"], payor_name=f["payor_name"], or_number=f["or_number"],
                   description="Team meal", receipt_image_id=data["receipt"]["id"],
                   encoding_started_at=started.json()["started_at"])
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 201, res.text
    exp = res.json()["expense"]
    assert exp["receipts"][0]["id"] == data["receipt"]["id"]
    assert exp["is_valid_receipt"] is True

    corrections = [l for l in ActivityLogRepository.get_by_entity(db_session, "receipt_images", data["receipt"]["id"])
                   if l.action_type == "OCR_FIELD_CORRECTED"]
    assert [json.loads(c.details_json)["field"] for c in corrections] == ["total_amount"]
    created = [l for l in ActivityLogRepository.get_by_entity(db_session, "expenses", exp["id"]) if l.action_type == "EXPENSE_CREATED"][0]
    details = json.loads(created.details_json)
    assert details["entry_mode"] == "OCR" and details["ocr_corrections"] == 1
    assert details["encoding_seconds"] is not None

    # The same scan cannot be linked twice
    assert client.post("/api/expenses", headers=enc, json=body).status_code == 400


def test_attach_photo_to_manual_expense(client, login, project_setup, payload):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    exp = client.post("/api/expenses", headers=enc, json=payload(
        project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "99.00"}], "99.00")).json()["expense"]
    res = client.post(f"/api/expenses/{exp['id']}/receipts", headers=enc, files={"file": ("r.png", png_bytes(), "image/png")})
    assert res.status_code == 201, res.text
    assert len(res.json()["expense"]["receipts"]) == 1


# ------------------------------------------------------------------- Drive
class FakeDrive:
    """Minimal Google token + Drive v3 API for httpx.MockTransport."""
    def __init__(self, fail_upload=False):
        self.fail_upload = fail_upload
        self.folders = {}
        self.files = {}
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        assert request.headers["Authorization"] == "Bearer tok"
        if request.url.path == "/drive/v3/files" and request.method == "GET":
            q = request.url.params["q"]
            name = q.split("name = '")[1].split("'")[0]
            hit = [{"id": fid, "name": n} for fid, n in self.folders.items() if n == name]
            return httpx.Response(200, json={"files": hit})
        if request.url.path == "/drive/v3/files" and request.method == "POST":
            body = json.loads(request.content)
            fid = f"folder{len(self.folders) + 1}"
            self.folders[fid] = body["name"]
            return httpx.Response(200, json={"id": fid})
        if request.url.path == "/upload/drive/v3/files":
            if self.fail_upload:
                return httpx.Response(503, text="backend error")
            fid = f"file{len(self.files) + 1}"
            self.files[fid] = request.content
            return httpx.Response(200, json={"id": fid, "webViewLink": f"https://drive.google.com/file/d/{fid}/view"})
        if request.url.path.startswith("/drive/v3/files/"):
            return httpx.Response(200, content=b"bytes-from-drive")
        return httpx.Response(404)


def _drive_settings(monkeypatch):
    monkeypatch.setattr(settings, "GDRIVE_CLIENT_ID", "cid")
    monkeypatch.setattr(settings, "GDRIVE_CLIENT_SECRET", "secret")
    monkeypatch.setattr(settings, "GDRIVE_REFRESH_TOKEN", "refresh")
    monkeypatch.setattr(settings, "GDRIVE_FOLDER_ID", "")
    GoogleDriveStorageAdapter.reset_cache()


def test_drive_adapter_creates_project_folder_and_uploads(monkeypatch):
    _drive_settings(monkeypatch)
    fake = FakeDrive()
    adapter = GoogleDriveStorageAdapter(client=httpx.Client(transport=httpx.MockTransport(fake)))
    meta = adapter.save_file(b"img", "receipt.png", folder="DOST-T-01", content_type="image/png")
    assert meta["gdrive_file_id"] == "file1"
    assert meta["gdrive_view_url"].endswith("/file1/view")
    assert sorted(fake.folders.values()) == ["DOST-T-01", "Liquidio Receipts"]
    assert b"img" in fake.files["file1"]
    # Folder lookups are cached on the second upload
    adapter.save_file(b"img2", "r2.png", folder="DOST-T-01", content_type="image/png")
    assert len(fake.folders) == 2
    assert adapter.get_file("file1") == b"bytes-from-drive"


def test_drive_mode_archives_confirmed_receipt_and_retries_failures(client, login, project_setup, payload, monkeypatch, db_session):
    _drive_settings(monkeypatch)
    monkeypatch.setattr(settings, "STORAGE_MODE", "drive")
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)

    failing = FakeDrive(fail_upload=True)
    monkeypatch.setattr(receipt_service, "get_archive_adapter",
                        lambda: GoogleDriveStorageAdapter(client=httpx.Client(transport=httpx.MockTransport(failing))))
    rid = scan(client, enc, project["id"]).json()["receipt"]["id"]
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "50.00"}],
                   "50.00", receipt_image_id=rid)
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 201
    assert any("kept locally" in n for n in res.json()["notices"])
    assert res.json()["expense"]["receipts"][0]["storage_status"] == "PENDING_SYNC"

    working = FakeDrive()
    monkeypatch.setattr(receipt_service, "get_archive_adapter",
                        lambda: GoogleDriveStorageAdapter(client=httpx.Client(transport=httpx.MockTransport(working))))
    sync = client.post("/api/receipts/sync", headers=admin)
    assert sync.status_code == 200 and sync.json()["archived"] == 1 and sync.json()["still_pending"] == 0
    receipt = client.get(f"/api/receipts/{rid}", headers=enc).json()
    assert receipt["storage_status"] == "DRIVE" and receipt["gdrive_file_id"] == "file1"


def test_capabilities_report_fallbacks(client, login):
    admin, _ = login("admin1")
    data = client.get("/api/system/capabilities", headers=admin).json()
    assert data == {"ocr_engine": "none", "ocr_available": False, "storage_mode": "local",
                    "drive_configured": settings.drive_configured, "ai_narrative": "template", "max_upload_mb": settings.MAX_UPLOAD_MB}


def test_parser_tolerates_common_ocr_errors():
    text = """CEBU OFFICE DEPOT INC.
88 Osmena Blvd, Cebu City 6000
Dan:05/14/2026
0R No.: 0012457
(TOTALAMOUNTDUE 1,245.50
CASH 1,500.00"""
    f = parse_receipt_text(text)
    assert f["or_number"]["value"] == "0012457"         # zero read for the letter O
    assert f["total_amount"] == {"value": "1245.50", "confidence": "HIGH"}  # label without spaces
    assert f["vendor_address"]["value"] == "88 Osmena Blvd, Cebu City 6000"  # date line not taken as address


def test_drive_mode_archives_at_scan_time_and_marks_lost_files(client, login, project_setup, payload, monkeypatch, db_session):
    """Hosted servers lose their disk on restart, so Drive mode uploads right after the scan."""
    import os
    _drive_settings(monkeypatch)
    monkeypatch.setattr(settings, "STORAGE_MODE", "drive")
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    drive = FakeDrive()
    monkeypatch.setattr(receipt_service, "get_archive_adapter",
                        lambda: GoogleDriveStorageAdapter(client=httpx.Client(transport=httpx.MockTransport(drive))))

    scanned = scan(client, enc, project["id"]).json()
    assert scanned["receipt"]["storage_status"] == "DRIVE" and scanned["receipt"]["gdrive_file_id"] == "file1"
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "75.00"}],
                   "75.00", receipt_image_id=scanned["receipt"]["id"])
    assert client.post("/api/expenses", headers=enc, json=body).status_code == 201
    assert len(drive.files) == 1  # not uploaded a second time on confirm

    # Local copy deleted (server restart) and Drive unreachable: the file can still be served from Drive
    from backend.app.models.receipt_image import ReceiptImage
    rec = db_session.get(ReceiptImage, scanned["receipt"]["id"])
    os.remove(rec.local_path)
    img = client.get(f"/api/receipts/{rec.id}/file", headers=enc)
    assert img.status_code == 200 and img.content == b"bytes-from-drive"

    # A scan whose local copy vanished before any successful upload is marked MISSING, not retried forever
    failing = FakeDrive(fail_upload=True)
    monkeypatch.setattr(receipt_service, "get_archive_adapter",
                        lambda: GoogleDriveStorageAdapter(client=httpx.Client(transport=httpx.MockTransport(failing))))
    lost = scan(client, enc, project["id"]).json()["receipt"]
    assert lost["storage_status"] == "PENDING_SYNC"
    db_session.expire_all()
    os.remove(db_session.get(ReceiptImage, lost["id"]).local_path)
    body2 = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "80.00"}],
                    "80.00", receipt_image_id=lost["id"], or_number="OR-LOST")
    res = client.post("/api/expenses", headers=enc, json=body2)
    assert res.status_code == 201
    assert res.json()["expense"]["receipts"][0]["storage_status"] == "MISSING"
    assert any("attach the photo again" in n for n in res.json()["notices"])
