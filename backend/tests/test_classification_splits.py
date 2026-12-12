"""REQ-301 rule suggestions, REQ-302 splits + override, REQ-303 personal portion, REQ-105 OR number, REQ-203 payor."""
from decimal import Decimal

from backend.app.models.classification_rule import ClassificationRule
from backend.app.models.line_item_budget import LineItemBudget
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.services.classification_service import ClassificationService
from backend.app.services.expense_validation_service import infer_payor_type


def _rule(db, keyword, source, priority=100):
    r = ClassificationRule(keyword_or_category=keyword, funding_source=source, priority=priority, is_active=True)
    db.add(r)
    db.commit()
    return r


def test_rule_engine_is_deterministic_and_whole_word(db_session):
    rules = [
        _rule(db_session, "travel", "DOST_REIMBURSABLE", 20),
        _rule(db_session, "electricity", "CITU_COUNTERPART", 10),
        _rule(db_session, "supplies", "DOST_REIMBURSABLE", 30),
    ]
    s = ClassificationService.suggest_for(rules, None, "VECO", "Electricity bill for lab", None)
    assert s.funding_source == "CITU_COUNTERPART" and s.rule_keyword == "electricity" and not s.is_default
    # 'unravel' must not match 'travel'
    s = ClassificationService.suggest_for(rules, None, "Unravel Cafe", "snacks", None)
    assert s.is_default and s.funding_source == "DOST_REIMBURSABLE"
    # priority decides when two rules match
    s = ClassificationService.suggest_for(rules, None, "Shop", "travel supplies and electricity", None)
    assert s.rule_keyword == "electricity"


def test_suggest_endpoint_uses_line_item_and_offers_split(client, login, project_setup, db_session):
    admin, _ = login("admin1")
    project, items = project_setup(admin)
    _rule(db_session, "supplies", "DOST_REIMBURSABLE", 30)
    res = client.post("/api/classification/suggest", headers=admin, json={
        "project_id": project["id"], "line_item_id": items[0]["id"],
        "vendor_name": "National Book Store", "description": "bond paper", "amount": "12000.00",
    })
    assert res.status_code == 200
    data = res.json()
    assert data["funding_source"] == "DOST_REIMBURSABLE"
    assert data["rule_keyword"] == "supplies"  # matched through the line-item category name
    parts = {p["funding_source"]: Decimal(p["amount"]) for p in data["suggested_split"]}
    assert parts == {"DOST_REIMBURSABLE": Decimal("10000.00"), "CITU_COUNTERPART": Decimal("2000.00")}


def test_rule_crud_admin_only(client, login, db_session):
    admin, _ = login("admin1")
    enc, _ = login("enc1", "ENCODER")
    body = {"keyword_or_category": "Orientation", "funding_source": "CITU_COUNTERPART", "priority": 5}
    assert client.post("/api/classification-rules", headers=enc, json=body).status_code == 403
    res = client.post("/api/classification-rules", headers=admin, json=body)
    assert res.status_code == 201 and res.json()["keyword_or_category"] == "orientation"
    rid = res.json()["id"]
    res = client.put(f"/api/classification-rules/{rid}", headers=admin, json={**body, "is_active": False})
    assert res.status_code == 200 and res.json()["is_active"] is False
    assert sorted(l.action_type for l in ActivityLogRepository.get_by_entity(db_session, "classification_rules", rid)) == ["RULE_CREATED", "RULE_UPDATED"]
    assert len(client.get("/api/classification-rules", headers=enc).json()) == 1


def test_split_must_sum_to_total(client, login, project_setup, payload):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, items = project_setup(admin)
    body = payload(project["id"], [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": items[0]["id"], "amount": "600.00"},
        {"funding_source": "CITU_COUNTERPART", "line_item_id": items[0]["id"], "amount": "300.00"},
    ], "1000.00")
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 400
    assert "must sum exactly" in res.json()["detail"] and "unallocated PHP 100.00" in res.json()["detail"]


def test_split_across_sources_items_and_personal_portion(client, login, project_setup, payload, db_session):
    admin, _ = login("enc_admin_setup")
    enc, user = login("enc_admin", "ENCODER")
    project, (a, b) = project_setup(admin)
    body = payload(project["id"], [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": b["id"], "amount": "3000.00"},
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "1000.00"},
        {"funding_source": "CITU_COUNTERPART", "line_item_id": b["id"], "amount": "800.00"},
        {"funding_source": "NON_REIMBURSABLE", "amount": "200.00"},
    ], "5000.00", description="Field travel fare and meals")
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 201, res.text
    exp = res.json()["expense"]
    assert exp["funding_source"] == "SPLIT"
    assert len(exp["splits"]) == 4
    assert exp["or_number"] == "OR-1001"

    db_session.expire_all()
    item_a, item_b = db_session.get(LineItemBudget, a["id"]), db_session.get(LineItemBudget, b["id"])
    assert Decimal(str(item_b.remaining_dost)) == Decimal("5000.00")
    assert Decimal(str(item_b.remaining_citu)) == Decimal("1200.00")
    assert Decimal(str(item_a.remaining_dost)) == Decimal("9000.00")
    assert Decimal(str(item_a.remaining_citu)) == Decimal("5000.00")  # personal portion touches no budget

    actions = [l.action_type for l in ActivityLogRepository.get_by_entity(db_session, "expenses", exp["id"])]
    assert "EXPENSE_SPLIT" in actions and "EXPENSE_CREATED" in actions


def test_claimable_portion_needs_line_item(client, login, project_setup, payload):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, _ = project_setup(admin)
    res = client.post("/api/expenses", headers=enc, json=payload(
        project["id"], [{"funding_source": "DOST_REIMBURSABLE", "amount": "100.00"}], "100.00"))
    assert res.status_code == 400 and "line item" in res.json()["detail"]


def test_override_against_rule_requires_justification(client, login, project_setup, payload, db_session):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    _rule(db_session, "electricity", "CITU_COUNTERPART", 10)
    splits = [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "1500.00"}]
    body = payload(project["id"], splits, "1500.00", vendor_name="VECO", description="Electricity for the lab")
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 400 and "Justification is required" in res.json()["detail"]

    body["override_reason"] = "Dedicated meter for the DOST-funded equipment only"
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 201, res.text
    exp = res.json()["expense"]
    assert exp["suggested_funding_source"] == "CITU_COUNTERPART"
    assert exp["splits"][0]["is_overridden"] is True
    assert exp["splits"][0]["override_reason"].startswith("Dedicated meter")
    overrides = ActivityLogRepository.get_by_entity(db_session, "split_allocations", exp["splits"][0]["id"])
    assert overrides[0].action_type == "CLASSIFICATION_OVERRIDDEN"


def test_no_rule_match_needs_no_justification(client, login, project_setup, payload):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    body = payload(project["id"], [{"funding_source": "CITU_COUNTERPART", "line_item_id": a["id"], "amount": "100.00"}], "100.00")
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 201
    assert res.json()["expense"]["splits"][0]["is_overridden"] is False


def test_payor_is_read_from_name():
    assert infer_payor_type("Cebu Institute of Technology - University") == "INSTITUTION"
    assert infer_payor_type("CIT-U Research Office") == "INSTITUTION"
    assert infer_payor_type("Juan Dela Cruz", "INSTITUTION") == "PERSONAL"
    assert infer_payor_type("", None) == "BLANK"
    assert infer_payor_type("CIT-U", "PERSONAL") == "PERSONAL"


def test_personal_payor_name_flags_receipt_even_if_declared_institution(client, login, project_setup, payload):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "250.00"}],
                   "250.00", payor_name="Maria Santos", payor_type="INSTITUTION")
    res = client.post("/api/expenses", headers=enc, json=body)
    data = res.json()
    assert data["expense"]["payor_type"] == "PERSONAL"
    assert data["validation"]["is_valid_receipt"] is False
    assert data["validation"]["checks"]["payor"] is False


def test_duplicate_or_number_warns(client, login, project_setup, payload):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "100.00"}], "100.00")
    first = client.post("/api/expenses", headers=enc, json=body).json()
    second = client.post("/api/expenses", headers=enc, json=body).json()
    assert not any("duplicate" in w.lower() for w in first["validation"]["warnings"])
    assert any(f"#{first['expense']['id']}" in w for w in second["validation"]["warnings"])


def test_edit_returned_expense_replaces_splits_and_balances(client, login, project_setup, payload, db_session):
    enc, enc_user = login("enc1", "ENCODER")
    admin, _ = login("admin1")
    project, (a, b) = project_setup(admin)
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "2000.00"}], "2000.00")
    exp = client.post("/api/expenses", headers=enc, json=body).json()["expense"]

    edit = {k: v for k, v in body.items() if k != "project_id"}
    edit.update(total_amount="2500.00", or_number="OR-2002", splits=[
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": b["id"], "amount": "2500.00"}])
    res = client.put(f"/api/expenses/{exp['id']}", headers=enc, json=edit)
    assert res.status_code == 200, res.text
    assert res.json()["expense"]["or_number"] == "OR-2002"

    db_session.expire_all()
    assert Decimal(str(db_session.get(LineItemBudget, a["id"]).remaining_dost)) == Decimal("10000.00")
    assert Decimal(str(db_session.get(LineItemBudget, b["id"]).remaining_dost)) == Decimal("5500.00")
    logs = [l for l in ActivityLogRepository.get_by_entity(db_session, "expenses", exp["id"]) if l.action_type == "EXPENSE_UPDATED"]
    assert len(logs) == 1

    # Another encoder may not edit it
    other, _ = login("enc2", "ENCODER")
    assert client.put(f"/api/expenses/{exp['id']}", headers=other, json=edit).status_code == 403


def test_accepting_the_suggested_budget_split_is_not_an_override(client, login, project_setup, payload, db_session):
    admin, _ = login("admin1_setup")
    enc, _ = login("admin1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    _rule(db_session, "supplies", "DOST_REIMBURSABLE", 30)
    # 12,000 against a 10,000 DOST balance: the engine suggests DOST 10,000 + CIT-U 2,000
    body = payload(project["id"], [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "10000.00"},
        {"funding_source": "CITU_COUNTERPART", "line_item_id": a["id"], "amount": "2000.00"},
    ], "12000.00")
    res = client.post("/api/expenses", headers=enc, json=body)
    assert res.status_code == 201, res.text
    assert not any(s["is_overridden"] for s in res.json()["expense"]["splits"])

    # A different split against the same rule still needs a justification
    body["splits"] = [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "1.00"},
        {"funding_source": "CITU_COUNTERPART", "line_item_id": a["id"], "amount": "11999.00"},
    ]
    body["or_number"] = "OR-2"
    assert client.post("/api/expenses", headers=enc, json=body).status_code == 400
