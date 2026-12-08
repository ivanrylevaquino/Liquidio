"""Readable KPIs and reports: baselines (Table 4.3), per-report K1, OCR field stats, SUS detail, report summaries."""
import io
from datetime import datetime, timedelta, timezone

from openpyxl import load_workbook
from PIL import Image
from pypdf import PdfReader

from backend.app.ocr.engines import OcrEngine, OcrResult
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.services import receipt_service
from backend.app.services.kpi_service import sus_band

TEXT = """CEBU OFFICE DEPOT INC.
88 Osmena Blvd, Cebu City 6000
VAT REG TIN: 004-512-338-000
OR No.: 0012457
Date: 05/14/2026
Sold to: CIT-U
TOTAL AMOUNT DUE 1,245.50"""


class Fake(OcrEngine):
    name = "fake"

    def available(self):
        return True

    def extract_text(self, img):
        return OcrResult(text=TEXT, engine="fake", mean_confidence=0.9, elapsed_ms=5)


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_baselines_roundtrip_roles_and_log(client, login, db_session):
    appr, _ = login("head1", "APPROVER")
    enc, _ = login("enc1", "ENCODER")
    rows = client.get("/api/kpi/baselines", headers=appr).json()["rows"]
    assert [r["key"] for r in rows] == ["phase1", "phase2", "phase3", "phase4", "k1", "k2"]
    assert all(r["as_is_minutes"] is None for r in rows)

    body = {"rows": [
        {"key": "phase1", "as_is_minutes": "42", "to_be_minutes": "18.5"},
        {"key": "phase4", "as_is_minutes": "190", "to_be_minutes": "35"},
        {"key": "k1", "as_is_minutes": "180", "to_be_minutes": "999", "note": "Expensify + spreadsheet"},
    ]}
    assert client.put("/api/kpi/baselines", headers=enc, json=body).status_code == 403
    res = client.put("/api/kpi/baselines", headers=appr, json=body)
    assert res.status_code == 200
    data = {r["key"]: r for r in res.json()["rows"]}
    assert data["phase1"]["to_be_minutes"] == "18.50"
    assert data["k1"]["as_is_minutes"] == "180.00" and data["k1"]["to_be_minutes"] is None  # measured by the system
    assert res.json()["updated_by"] == "Test Head1"
    assert any(l.action_type == "BASELINES_UPDATED" for l in ActivityLogRepository.get_all(db_session))

    bad = client.put("/api/kpi/baselines", headers=appr, json={"rows": [{"key": "phase9", "as_is_minutes": "1"}]})
    assert bad.status_code == 400
    neg = client.put("/api/kpi/baselines", headers=appr, json={"rows": [{"key": "phase2", "as_is_minutes": "-3"}]})
    assert neg.status_code == 422


def test_kpi_per_report_times_and_ocr_field_stats(client, login, project_setup, payload, monkeypatch):
    admin, _ = login("admin1")
    enc, _ = login("enc1", "ENCODER")
    appr, _ = login("head1", "APPROVER")
    project, (a, _b) = project_setup(admin)
    monkeypatch.setattr(receipt_service, "get_ocr_engine", lambda: Fake())

    # Two OCR receipts: one confirmed as read, one with the total corrected and the address typed in
    ids = []
    for i, (total, address) in enumerate((("1245.50", "88 Osmena Blvd, Cebu City 6000"), ("1300.00", "Somewhere else"))):
        rid = client.post("/api/receipts/scan", headers=enc, data={"project_id": str(project["id"])},
                          files={"file": ("r.png", _png(), "image/png")}).json()["receipt"]["id"]
        body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": total}], total,
                       vendor_name="CEBU OFFICE DEPOT INC", vendor_tin="004-512-338-000", vendor_address=address,
                       expense_date="2026-05-14", payor_name="CIT-U", or_number=f"0012457-{i}" if i else "0012457",
                       receipt_image_id=rid)
        ids.append(client.post("/api/expenses", headers=enc, json=body).json()["expense"]["id"])
    for eid in ids:
        client.post(f"/api/expenses/{eid}/approve", headers=appr, json={})
    rep = client.post(f"/api/projects/{project['id']}/reports", headers=enc, json={
        "period_start": "2026-05-01", "period_end": "2026-05-31", "expense_ids": ids,
        "report_started_at": (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()}).json()

    k = client.get(f"/api/kpi/summary?project_id={project['id']}", headers=admin).json()
    assert [r["report_number"] for r in k["k1_reports"]] == [rep["summary"]["report_number"]]
    assert 19 <= k["k1_reports"][0]["minutes"] <= 21
    assert k["ocr_receipts_confirmed"] == 2
    fields = {f["field"]: f for f in k["ocr_fields"]}
    assert fields["total_amount"]["corrected"] == 1 and fields["total_amount"]["kept_pct"] == 50.0
    assert fields["vendor_address"]["corrected"] == 1
    assert fields["vendor_tin"]["kept_pct"] == 100.0
    assert fields["or_number"]["corrected"] == 1  # second receipt's OR number differs from what OCR read


def test_sus_detail_and_band(client, login):
    admin, _ = login("admin1")
    client.post("/api/sus", headers=admin, json={"answers": [5, 1, 5, 1, 5, 1, 5, 1, 5, 2]})
    client.post("/api/sus", headers=admin, json={"answers": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2]})
    s = client.get("/api/sus/summary", headers=admin).json()
    assert s["scores"] == [75.0, 97.5]
    assert s["item_contributions"][0] == 3.5 and s["item_contributions"][9] == 3.0
    assert s["band"] == "Excellent"
    assert (sus_band(None), sus_band(50), sus_band(60), sus_band(72), sus_band(90)) == (None, "Poor", "OK", "Good", "Excellent")


def test_report_has_readable_summary_and_export_charts(client, login, project_setup, payload):
    admin, _ = login("admin1")
    enc, _ = login("enc1", "ENCODER")
    appr, _ = login("head1", "APPROVER")
    project, (a, b) = project_setup(admin)
    e1 = client.post("/api/expenses", headers=enc, json=payload(project["id"], [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "9000.00"}], "9000.00", expense_date="2026-02-10")).json()["expense"]
    e2 = client.post("/api/expenses", headers=enc, json=payload(project["id"], [
        {"funding_source": "CITU_COUNTERPART", "line_item_id": b["id"], "amount": "500.00"}], "500.00",
        expense_date="2026-03-02", or_number="OR-2")).json()["expense"]
    for e in (e1, e2):
        client.post(f"/api/expenses/{e['id']}/approve", headers=appr, json={})
    rep = client.post(f"/api/projects/{project['id']}/reports", headers=enc, json={
        "period_start": "2026-02-01", "period_end": "2026-06-30", "expense_ids": [e1["id"], e2["id"]]}).json()
    assert rep["period_label"] == "1 February – 30 June 2026"
    assert "PHP 9,000.00" in rep["summary_text"] and "1 February – 30 June 2026" in rep["summary_text"]

    rid = rep["summary"]["id"]
    wb = load_workbook(io.BytesIO(client.get(f"/api/reports/{rid}/export?format=xlsx", headers=enc).content))
    assert wb.sheetnames[0] == "Form 3-A (DOST)" and wb.sheetnames[-1] == "Summary"
    summary = wb["Summary"]
    assert len(summary._charts) == 2
    assert any("PHP 9,000.00" in str(c.value) for row in summary.iter_rows() for c in row if c.value)

    pdf = PdfReader(io.BytesIO(client.get(f"/api/reports/{rid}/export?format=pdf", headers=enc).content))
    last = pdf.pages[-1].extract_text()
    assert "Summary and charts" in last and "DOST budget per line item" in last and "MOOE-01" in last
