"""REQ-104 dashboard, REQ-405 KPI timestamps, REQ-406 SUS, REQ-407 security headers / secret handling."""
from datetime import date
from decimal import Decimal

from backend.app.core import config
from backend.app.services.budget_summary_service import BudgetSummaryService
from backend.app.services.kpi_service import sus_score


def test_budget_summary_per_line_item(client, login, project_setup, payload, db_session):
    admin, _ = login("admin1")
    enc, _ = login("enc1", "ENCODER")
    appr, _ = login("head1", "APPROVER")
    project, (a, b) = project_setup(admin)
    pid = project["id"]
    x = client.post("/api/expenses", headers=enc, json=payload(pid, [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "8500.00"},
        {"funding_source": "NON_REIMBURSABLE", "amount": "100.00"}], "8600.00", expense_date="2026-03-02")).json()["expense"]
    client.post(f"/api/expenses/{x['id']}/approve", headers=appr, json={})
    client.post("/api/expenses", headers=enc, json=payload(pid, [
        {"funding_source": "CITU_COUNTERPART", "line_item_id": b["id"], "amount": "2500.00"}], "2500.00", expense_date="2026-04-15", or_number="OR-7"))

    data = client.get(f"/api/projects/{pid}/budget-summary", headers=enc).json()
    rows = {r["item_code"]: r for r in data["items"]}
    assert rows["MOOE-01"]["pct_dost"] == 85.0 and rows["MOOE-01"]["status"] == "WARNING"
    assert rows["MOOE-02"]["status"] == "OVER" and Decimal(rows["MOOE-02"]["remaining_citu"]) == Decimal("-500.00")
    assert Decimal(rows["MOOE-02"]["pending_citu"]) == Decimal("2500.00")
    assert Decimal(data["totals"]["non_reimbursable"]) == Decimal("100.00")
    assert [m["month"] for m in data["monthly"]] == ["2026-03", "2026-04"]
    assert any("MOOE-02" in w for w in data["warnings"])

    summary = BudgetSummaryService.summary(db_session, pid, today=date(2026, 7, 2))
    assert 49 < summary.timeline_elapsed_pct < 51


def test_kpi_summary_from_activity_log(client, login, project_setup, payload):
    admin, _ = login("admin1")
    enc, _ = login("enc1", "ENCODER")
    project, (a, _b) = project_setup(admin)
    started = client.post("/api/kpi/events", headers=enc, json={"event_type": "ENCODING_STARTED", "project_id": project["id"]}).json()
    client.post("/api/expenses", headers=enc, json=payload(project["id"], [
        {"funding_source": "DOST_REIMBURSABLE", "line_item_id": a["id"], "amount": "10.00"}], "10.00",
        encoding_started_at=started["started_at"]))
    assert client.get("/api/kpi/summary", headers=enc).status_code == 200
    data = client.get(f"/api/kpi/summary?project_id={project['id']}", headers=admin).json()
    assert data["k2_encoding_seconds"]["count"] == 1
    assert data["k2_encoding_seconds_manual"]["count"] == 1
    assert data["k5_evidence_linkage_pct"] == 0.0
    assert data["k8_funding_coverage_pct"] == 100.0
    assert data["expenses_total"] == 1


def test_sus_scoring_and_summary(client, login):
    assert sus_score([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]) == 100.0
    assert sus_score([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]) == 0.0
    assert sus_score([3] * 10) == 50.0
    admin, _ = login("admin1")
    enc, _ = login("enc1", "ENCODER")
    assert client.post("/api/sus", headers=enc, json={"answers": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2]}).json()["score"] == 75.0
    assert client.post("/api/sus", headers=enc, json={"answers": [6] * 10}).status_code == 400
    client.post("/api/sus", headers=admin, json={"answers": [3] * 10})
    summary = client.get("/api/sus/summary", headers=admin).json()
    assert summary["responses"] == 2 and summary["mean"] == 62.5 and summary["meets_target"] is False


def test_security_headers_present(client):
    res = client.get("/api/health")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"


def test_published_jwt_secrets_are_never_used():
    assert "supersecret-liquidio-dost-jwt-key-2026-citu" in config.LEAKED_JWT_SECRETS
    assert config.settings.JWT_SECRET not in config.LEAKED_JWT_SECRETS
    assert config.settings.JWT_SECRET


def test_repeated_failed_logins_are_throttled(client, create_user, db_session):
    from backend.app.repositories.activity_log_repository import ActivityLogRepository
    create_user("target", "ENCODER", "rightPassword1")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "target", "password": "wrong-guess"}).status_code == 401
    locked = client.post("/api/auth/login", json={"username": "target", "password": "rightPassword1"})
    assert locked.status_code == 429 and "Retry-After" in locked.headers
    assert any(l.action_type == "LOGIN_LOCKED" for l in ActivityLogRepository.get_all(db_session))
    # A different account from the same client is not affected
    create_user("other", "ENCODER", "otherPassword1")
    assert client.post("/api/auth/login", json={"username": "other", "password": "otherPassword1"}).status_code == 200


def test_cors_allows_configured_frontend_only():
    """Building a fresh app picks up CORS settings (the Vercel-hosted frontend case)."""
    import importlib
    from fastapi.testclient import TestClient
    from backend.app.core.config import settings
    import backend.app.main as main_module
    old_origins, old_regex = settings.CORS_ORIGINS, settings.CORS_ORIGIN_REGEX
    try:
        settings.CORS_ORIGINS = "https://liquidio.vercel.app"
        settings.CORS_ORIGIN_REGEX = r"https://liquidio-[a-z0-9-]+\.vercel\.app"
        fresh = importlib.reload(main_module).app
        c = TestClient(fresh)
        pre = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}
        ok = c.options("/api/auth/login", headers={"Origin": "https://liquidio.vercel.app", **pre})
        assert ok.headers.get("access-control-allow-origin") == "https://liquidio.vercel.app"
        preview = c.options("/api/auth/login", headers={"Origin": "https://liquidio-git-main-team.vercel.app", **pre})
        assert preview.headers.get("access-control-allow-origin") == "https://liquidio-git-main-team.vercel.app"
        evil = c.options("/api/auth/login", headers={"Origin": "https://evil.example", **pre})
        assert "access-control-allow-origin" not in evil.headers
    finally:
        settings.CORS_ORIGINS, settings.CORS_ORIGIN_REGEX = old_origins, old_regex
        importlib.reload(main_module)


def test_force_https_redirects_but_keeps_health_check():
    import importlib
    from fastapi.testclient import TestClient
    from backend.app.core.config import settings
    import backend.app.main as main_module
    try:
        settings.FORCE_HTTPS = True
        c = TestClient(importlib.reload(main_module).app, base_url="http://testserver")
        assert c.get("/api/health").status_code == 200
        r = c.get("/api/projects", follow_redirects=False)
        assert r.status_code == 308 and r.headers["location"].startswith("https://")
        secure = TestClient(main_module.app, base_url="https://testserver")
        assert secure.get("/api/health").headers["strict-transport-security"].startswith("max-age=")
    finally:
        settings.FORCE_HTTPS = False
        importlib.reload(main_module)


def test_head_requests_are_answered_for_uptime_monitors(client):
    """UptimeRobot checks with HEAD; a 405 made the monitor report the site as down."""
    import os
    from backend.app.main import FRONTEND_DIST
    res = client.head("/api/health")
    assert res.status_code == 200 and res.content == b""
    if os.path.exists(FRONTEND_DIST):
        assert client.head("/projects").status_code == 200
        assert client.head("/login").headers["content-type"].startswith("text/html")


def test_health_reports_live_commit(client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc1234def5678")
    assert client.get("/api/health").json()["commit"] == "abc1234"
