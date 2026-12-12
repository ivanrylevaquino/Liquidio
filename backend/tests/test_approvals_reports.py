"""REQ-403 approvals + activity log, REQ-203 approver override, REQ-401 Form 3-A, REQ-405 export timing."""
import io
import json
from decimal import Decimal

from openpyxl import load_workbook

from backend.app.models.expense import Expense
from backend.app.models.line_item_budget import LineItemBudget
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository


def _encode(client, headers, payload, project_id, splits, total, **kw):
    res = client.post("/api/expenses", headers=headers, json=payload(project_id, splits, total, **kw))
    assert res.status_code == 201, res.text
    return res.json()["expense"]


def _team(login, project_setup):
    admin, _ = login("admin1", "ADMIN")
    enc, enc_user = login("enc1", "ENCODER")
    appr, appr_user = login("head1", "APPROVER")
    project, items = project_setup(admin)
    return admin, enc, appr, project, items


def test_queue_approve_and_self_approval_block(client, login, project_setup, payload, db_session):
    admin, enc, appr, project, (a, _b) = _team(login, project_setup)
    enc_user = db_session.query(User).filter_by(username="enc1").one()
    exp = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "500.00"}], "500.00")

    queue = client.get(f"/api/approvals?project_id={project['id']}", headers=appr).json()
    assert [e["id"] for e in queue["items"]] == [exp["id"]] and queue["counts"]["PENDING_REVIEW"] == 1

    res = client.post(f"/api/expenses/{exp['id']}/approve", headers=appr, json={"comment": "OK"})
    assert res.status_code == 200 and res.json()["status"] == "APPROVED"
    assert res.json()["approved_by_name"] == "Test Head1"

    # Admins cannot review at all (REQ-402 matrix: review is APPROVER only)
    other = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "10.00"}], "10.00", or_number="OR-9")
    assert client.post(f"/api/expenses/{other['id']}/approve", headers=admin, json={}).status_code == 403
    # A user later promoted to APPROVER still cannot approve an expense they encoded
    enc_user.role = "APPROVER"
    db_session.commit()
    res = client.post(f"/api/expenses/{other['id']}/approve", headers=enc, json={})
    assert res.status_code == 403


def test_flagged_receipt_needs_override_to_approve(client, login, project_setup, payload, db_session):
    admin, enc, appr, project, (a, _b) = _team(login, project_setup)
    exp = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "800.00"}],
                  "800.00", expense_date="2025-12-20")  # before project start -> invalid
    assert exp["is_valid_receipt"] is False
    res = client.post(f"/api/expenses/{exp['id']}/approve", headers=appr, json={})
    assert res.status_code == 400 and "override" in res.json()["detail"]
    res = client.post(f"/api/expenses/{exp['id']}/approve", headers=appr,
                      json={"override_reason": "Purchase order dated within the project; receipt printed early by vendor."})
    assert res.status_code == 200
    assert res.json()["invalid_override_reason"].startswith("Purchase order")
    actions = {l.action_type for l in ActivityLogRepository.get_by_entity(db_session, "expenses", exp["id"])}
    assert {"RECEIPT_INVALID_OVERRIDE", "EXPENSE_APPROVED"} <= actions


def test_return_edit_resubmit_and_reject_releases_budget(client, login, project_setup, payload, db_session):
    admin, enc, appr, project, (a, _b) = _team(login, project_setup)
    exp = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "1000.00"}], "1000.00")
    assert client.post(f"/api/expenses/{exp['id']}/return", headers=appr, json={"comment": "x"}).status_code == 422
    res = client.post(f"/api/expenses/{exp['id']}/return", headers=appr, json={"comment": "Wrong OR number"})
    assert res.json()["status"] == "RETURNED" and res.json()["review_comment"] == "Wrong OR number"

    edit = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "1000.00"}], "1000.00", or_number="OR-1999")
    edit.pop("project_id")
    res = client.put(f"/api/expenses/{exp['id']}", headers=enc, json=edit)
    assert res.json()["expense"]["status"] == "PENDING_REVIEW"

    res = client.post(f"/api/expenses/{exp['id']}/reject", headers=appr, json={"comment": "Not a project expense"})
    assert res.json()["status"] == "REJECTED"
    db_session.expire_all()
    assert Decimal(str(db_session.get(LineItemBudget, a["id"]).remaining_dost)) == Decimal("10000.00")
    # A rejected expense no longer counts as spent when the budget is edited
    res = client.put(f"/api/projects/{project['id']}/line-items/{a['id']}", headers=admin,
                     json={"dost_allotment": "10000.00", "citu_allotment": "5000.00"})
    assert Decimal(res.json()["line_item"]["remaining_dost"]) == Decimal("10000.00")


def test_batch_approve_skips_flagged(client, login, project_setup, payload):
    admin, enc, appr, project, (a, _b) = _team(login, project_setup)
    ok = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "10.00"}], "10.00", or_number="A1")
    bad = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "10.00"}], "10.00", or_number="A2", vendor_name="")
    res = client.post("/api/approvals/batch-approve", headers=appr, json={"expense_ids": [ok["id"], bad["id"]]})
    data = res.json()
    assert data["approved"] == 1 and data["skipped"] == 1
    assert {r["expense_id"]: r["ok"] for r in data["results"]} == {ok["id"]: True, bad["id"]: False}


def test_activity_log_viewer_filters(client, login, project_setup, payload):
    admin, enc, appr, project, (a, _b) = _team(login, project_setup)
    exp = _encode(client, enc, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "10.00"}], "10.00")
    page = client.get("/api/activity-logs?action_type=EXPENSE_CREATED", headers=appr).json()
    assert page["total"] == 1 and page["items"][0]["entity_id"] == exp["id"]
    assert page["items"][0]["username"] == "enc1"
    assert "LOGIN_SUCCESS" in page["action_types"]
    assert client.get("/api/activity-logs?q=Cebu%20Office%20Depot", headers=admin).json()["total"] >= 1
    history = client.get(f"/api/expenses/{exp['id']}/history", headers=enc).json()
    assert history["items"][0]["action_type"] == "EXPENSE_CREATED"


def _approved(client, enc, appr, payload, project_id, splits, total, **kw):
    exp = _encode(client, enc, payload, project_id, splits, total, **kw)
    assert client.post(f"/api/expenses/{exp['id']}/approve", headers=appr, json={}).status_code == 200
    return exp


def test_generate_form_3a_with_annex_cumulative_and_exports(client, login, project_setup, payload, db_session):
    admin, enc, appr, project, (a, b) = _team(login, project_setup)
    pid = project["id"]
    e1 = _approved(client, enc, appr, payload, pid, [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "1200.00"}],
                   "1200.00", expense_date="2026-02-03", or_number="OR-1", vendor_name="Office Depot")
    e2 = _approved(client, enc, appr, payload, pid, [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": b["id"], "amount": "3000.00"},
        {"funding_source": "CITU_COUNTERPART", "line_item_id": b["id"], "amount": "500.00"},
        {"funding_source": "NON_REIMBURSABLE", "amount": "250.00"},
    ], "3750.00", expense_date="2026-02-10", or_number="OR-2", vendor_name="Cebu Pacific", description="Fare and meals")
    pending = _encode(client, enc, payload, pid, [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "5.00"}], "5.00", expense_date="2026-02-11", or_number="OR-3")

    eligible = client.get(f"/api/projects/{pid}/reports/eligible?period_start=2026-02-01&period_end=2026-02-28", headers=enc).json()
    assert [i["expense_id"] for i in eligible["items"]] == [e1["id"], e2["id"]]
    assert Decimal(eligible["items"][1]["non_reimbursable_amount"]) == Decimal("250.00")

    # A pending expense cannot be included
    bad = client.post(f"/api/projects/{pid}/reports", headers=enc, json={
        "period_start": "2026-02-01", "period_end": "2026-02-28", "expense_ids": [e1["id"], pending["id"]]})
    assert bad.status_code == 400 and "PENDING_REVIEW" in bad.json()["detail"]

    started = client.post("/api/kpi/events", headers=enc, json={"event_type": "REPORT_STARTED", "project_id": pid}).json()["started_at"]
    res = client.post(f"/api/projects/{pid}/reports", headers=enc, json={
        "period_start": "2026-02-01", "period_end": "2026-02-28", "expense_ids": [e2["id"], e1["id"]], "report_started_at": started})
    assert res.status_code == 201, res.text
    rep = res.json()
    assert rep["summary"]["report_number"] == "DOST-T-01-LR-2026-01"
    assert [i["or_number"] for i in rep["dost_items"]] == ["OR-1", "OR-2"]
    assert [Decimal(i["cumulative"]) for i in rep["dost_items"]] == [Decimal("1200.00"), Decimal("4200.00")]
    assert [Decimal(i["amount"]) for i in rep["citu_items"]] == [Decimal("500.00")]
    assert Decimal(rep["totals"]["dost_this_report"]) == Decimal("4200.00")
    assert Decimal(rep["totals"]["citu_this_report"]) == Decimal("500.00")
    assert any("Google Drive" in w for w in rep["warnings"])
    db_session.expire_all()
    assert db_session.get(Expense, e1["id"]).status == "LIQUIDATED"

    # The same expense cannot be liquidated twice
    again = client.post(f"/api/projects/{pid}/reports", headers=enc, json={
        "period_start": "2026-02-01", "period_end": "2026-02-28", "expense_ids": [e1["id"]]})
    assert again.status_code == 400 and "LIQUIDATED" in again.json()["detail"]

    # Second report carries the balance forward
    e3 = _approved(client, enc, appr, payload, pid, [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "800.00"}],
                   "800.00", expense_date="2026-03-05", or_number="OR-4")
    rep2 = client.post(f"/api/projects/{pid}/reports", headers=enc, json={
        "period_start": "2026-03-01", "period_end": "2026-03-31", "expense_ids": [e3["id"]]}).json()
    assert rep2["summary"]["report_number"] == "DOST-T-01-LR-2026-02"
    assert Decimal(rep2["totals"]["prior_cumulative_dost"]) == Decimal("4200.00")
    assert Decimal(rep2["dost_items"][0]["cumulative"]) == Decimal("5000.00")
    line_a = next(li for li in rep2["line_items"] if li["item_code"] == "MOOE-01")
    assert (Decimal(line_a["prior_dost"]), Decimal(line_a["this_report"]), Decimal(line_a["balance"])) == (Decimal("1200.00"), Decimal("800.00"), Decimal("8000.00"))

    # Exports
    xlsx = client.get(f"/api/reports/{rep['summary']['id']}/export?format=xlsx", headers=enc)
    assert xlsx.status_code == 200 and "DOST-T-01-LR-2026-01.xlsx" in xlsx.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(xlsx.content))
    assert wb.sheetnames[:3] == ["Form 3-A (DOST)", "Line-Item Summary", "CIT-U Annex"]
    values = [c for row in wb["Form 3-A (DOST)"].iter_rows(values_only=True) for c in row if c is not None]
    assert "OR-2" in values and 4200.0 in values
    pdf = client.get(f"/api/reports/{rep['summary']['id']}/export?format=pdf", headers=enc)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/api/reports/{rep['summary']['id']}/export?format=doc", headers=enc).status_code == 400

    exported = [l for l in ActivityLogRepository.get_by_entity(db_session, "liquidation_reports", rep["summary"]["id"]) if l.action_type == "REPORT_EXPORTED"]
    assert len(exported) == 2 and json.loads(exported[-1].details_json)["seconds_since_start"] is not None

    reports = client.get(f"/api/projects/{pid}/reports", headers=enc).json()
    assert len(reports) == 2


def test_report_insights_template_and_gemini(client, login, project_setup, payload, monkeypatch):
    import httpx
    from backend.app.core.config import settings
    from backend.app.services import insights_service

    admin, enc, appr, project, (a, _b) = _team(login, project_setup)
    e1 = _approved(client, enc, appr, payload, project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "9000.00"}],
                   "9000.00", or_number="OR-1")
    rep = client.post(f"/api/projects/{project['id']}/reports", headers=enc, json={
        "period_start": "2026-01-01", "period_end": "2026-12-31", "expense_ids": [e1["id"]]}).json()
    rid = rep["summary"]["id"]

    data = client.post(f"/api/reports/{rid}/insights", headers=enc).json()
    assert data["source"] == "template"
    assert "PHP 9,000.00" in data["narrative"] and "MOOE-01" in data["narrative"]
    assert data["narrative"].count("\n\n") == 2
    assert "close to their approved DOST allotment" in data["narrative"]  # 90% used
    assert data["budget_vs_actual"][0]["item_code"] == "MOOE-01"

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    seen = {}

    def gemini(request: httpx.Request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "AI paragraph one.\n\nTwo.\n\nThree."}]}}]})

    real_client = httpx.Client
    monkeypatch.setattr(insights_service.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(gemini)))
    data = client.post(f"/api/reports/{rid}/insights", headers=enc).json()
    assert data["source"] == "gemini" and data["narrative"].startswith("AI paragraph")
    assert "Cebu Office Depot" not in json.dumps(seen["body"])  # vendor names are not sent

    monkeypatch.setattr(insights_service.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    data = client.post(f"/api/reports/{rid}/insights", headers=enc).json()
    assert data["source"] == "template" and data["notes"]
