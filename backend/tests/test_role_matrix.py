"""Feature Completion Matrix: per-endpoint role rules (ENCODER / APPROVER / ADMIN)."""
import io

import pytest
from PIL import Image

def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (400, 600), "white").save(buf, format="PNG")
    return buf.getvalue()


PNG = _png()


@pytest.fixture
def team(login, project_setup):
    admin, _ = login("rm_admin", "ADMIN")
    enc, _ = login("rm_enc", "ENCODER")
    appr, _ = login("rm_appr", "APPROVER")
    project, items = project_setup(admin)
    return admin, enc, appr, project, items


def _body(payload, project, items, **kw):
    return payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": items[0]["id"], "amount": "100.00"}], "100.00", **kw)


def test_budgets_are_admin_only(client, team):
    admin, enc, appr, project, items = team
    new = {"item_code": "CO-1", "category_name": "Equipment", "dost_allotment": "1000", "citu_allotment": "0"}
    upd = {"dost_allotment": "12000.00", "citu_allotment": "5000.00"}
    base = f"/api/projects/{project['id']}/line-items"
    for h in (appr, enc):
        assert client.post(base, headers=h, json=new).status_code == 403
        assert client.put(f"{base}/{items[0]['id']}", headers=h, json=upd).status_code == 403
        assert client.get(base, headers=h).status_code == 200
    assert client.post(base, headers=admin, json=new).status_code == 201
    assert client.put(f"{base}/{items[0]['id']}", headers=admin, json=upd).status_code == 200


def test_encoding_and_scanning_are_encoder_only(client, team, payload):
    admin, enc, appr, project, items = team
    body = _body(payload, project, items)
    for h in (admin, appr):
        assert client.post("/api/expenses", headers=h, json=body).status_code == 403
        assert client.post("/api/expenses/manual", headers=h, json={
            "project_id": project["id"], "line_item_id": items[0]["id"], "funding_source": "DOST_REIMBURSABLE",
            "expense_date": "2026-05-01", "total_amount": "10.00"}).status_code == 403
        for path in ("/api/receipts/scan", "/api/receipts/ocr"):
            res = client.post(path, headers=h, data={"project_id": str(project["id"])}, files={"file": ("r.png", PNG, "image/png")})
            assert res.status_code == 403
    created = client.post("/api/expenses", headers=enc, json=body)
    assert created.status_code == 201, created.text
    eid = created.json()["expense"]["id"]
    for h in (admin, appr):
        assert client.put(f"/api/expenses/{eid}", headers=h, json=body).status_code == 403
        assert client.post(f"/api/expenses/{eid}/receipts", headers=h, files={"file": ("r.png", PNG, "image/png")}).status_code == 403
    res = client.post("/api/receipts/scan", headers=enc, data={"project_id": str(project["id"])}, files={"file": ("r.png", PNG, "image/png")})
    assert res.status_code == 201, res.text


def test_review_is_approver_only(client, team, payload):
    admin, enc, appr, project, items = team
    eid = client.post("/api/expenses", headers=enc, json=_body(payload, project, items)).json()["expense"]["id"]
    assert client.get("/api/approvals", headers=admin).status_code == 403
    assert client.get("/api/approvals", headers=enc).status_code == 403
    for action in ("approve", "return", "reject"):
        assert client.post(f"/api/expenses/{eid}/{action}", headers=admin, json={"comment": "x"}).status_code == 403
    assert client.post("/api/approvals/batch-approve", headers=admin, json={"expense_ids": [eid]}).status_code == 403
    assert client.get("/api/approvals", headers=appr).status_code == 200
    assert client.post(f"/api/expenses/{eid}/approve", headers=appr, json={"comment": "ok"}).status_code == 200
    # Activity log: APPROVER + ADMIN; history: everyone
    assert client.get("/api/activity-logs", headers=admin).status_code == 200
    assert client.get("/api/activity-logs", headers=appr).status_code == 200
    assert client.get("/api/activity-logs", headers=enc).status_code == 403
    for h in (admin, enc, appr):
        assert client.get(f"/api/expenses/{eid}/history", headers=h).status_code == 200


def test_form_3a_generate_export_insights(client, team, payload):
    admin, enc, appr, project, items = team
    pid = project["id"]
    eid = client.post("/api/expenses", headers=enc, json=_body(payload, project, items)).json()["expense"]["id"]
    assert client.post(f"/api/expenses/{eid}/approve", headers=appr, json={}).status_code == 200
    req = {"period_start": "2026-05-01", "period_end": "2026-05-31", "expense_ids": [eid]}
    assert client.post(f"/api/projects/{pid}/reports", headers=admin, json=req).status_code == 403
    first = client.post(f"/api/projects/{pid}/reports", headers=enc, json=req)
    assert first.status_code == 201, first.text
    rid = first.json()["summary"]["id"]
    eid2 = client.post("/api/expenses", headers=enc, json=_body(payload, project, items, or_number="OR-2")).json()["expense"]["id"]
    assert client.post(f"/api/expenses/{eid2}/approve", headers=appr, json={}).status_code == 200
    assert client.post(f"/api/projects/{pid}/reports", headers=appr, json={**req, "expense_ids": [eid2]}).status_code == 201
    assert client.get(f"/api/reports/{rid}/export?format=xlsx", headers=admin).status_code == 403
    assert client.post(f"/api/reports/{rid}/insights", headers=admin).status_code == 403
    for h in (enc, appr):
        assert client.get(f"/api/reports/{rid}/export?format=xlsx", headers=h).status_code == 200
        assert client.post(f"/api/reports/{rid}/insights", headers=h).status_code == 200
    # Viewing stays open to all logged-in users
    for h in (admin, enc, appr):
        assert client.get(f"/api/projects/{pid}/reports", headers=h).status_code == 200
        assert client.get(f"/api/reports/{rid}", headers=h).status_code == 200
        assert client.get(f"/api/projects/{pid}/reports/eligible?period_start=2026-05-01&period_end=2026-05-31", headers=h).status_code == 200


def test_evaluation_views_open_baseline_write_restricted(client, team):
    admin, enc, appr, *_ = team
    for h in (admin, enc, appr):
        for path in ("/api/kpi/summary", "/api/sus/summary", "/api/kpi/baselines"):
            assert client.get(path, headers=h).status_code == 200, path
    current = client.get("/api/kpi/baselines", headers=admin).json()
    assert client.put("/api/kpi/baselines", headers=enc, json=current).status_code == 403
    assert client.put("/api/kpi/baselines", headers=appr, json=current).status_code in (200, 422)
    assert client.put("/api/kpi/baselines", headers=admin, json=current).status_code in (200, 422)


def test_admin_only_areas_unchanged(client, team):
    admin, enc, appr, project, _ = team
    proj = {"project_code": "RM-2", "title": "Role matrix", "start_date": "2026-01-01", "end_date": "2026-02-01"}
    for h in (enc, appr):
        assert client.post("/api/projects", headers=h, json=proj).status_code == 403
        assert client.post("/api/users", headers=h, json={"username": "zz", "full_name": "Z", "password": "password123"}).status_code == 403
        assert client.post("/api/receipts/sync", headers=h).status_code == 403
    assert client.post("/api/projects", headers=admin, json=proj).status_code == 201
    


def test_user_list_hidden_from_encoders(client, team):
    admin, enc, appr, _, _ = team
    assert client.get("/api/users", headers=enc).status_code == 403
    assert client.get("/api/users", headers=appr).status_code == 200
    assert client.get("/api/users", headers=admin).status_code == 200


def test_only_own_encoder_attaches_receipt_while_editable(client, team, login, payload):
    admin, enc, appr, project, items = team
    other, _ = login("rm_enc2", "ENCODER")
    eid = client.post("/api/expenses", headers=enc, json=_body(payload, project, items)).json()["expense"]["id"]
    photo = {"file": ("r.png", PNG, "image/png")}
    assert client.post(f"/api/expenses/{eid}/receipts", headers=other, files=photo).status_code == 403
    assert client.post(f"/api/expenses/{eid}/receipts", headers=enc, files=photo).status_code == 201
    assert client.post(f"/api/expenses/{eid}/approve", headers=appr, json={"comment": None, "override_reason": "Checked by the project head in person."}).status_code == 200
    assert client.post(f"/api/expenses/{eid}/receipts", headers=enc, files=photo).status_code == 400
