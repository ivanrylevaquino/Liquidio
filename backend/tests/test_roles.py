"""REQ-402: Encoder / Approver / Admin separation."""
from backend.app.repositories.activity_log_repository import ActivityLogRepository


def test_login_returns_role(login, client):
    headers, _ = login("enc1", "ENCODER")
    me = client.get("/api/auth/me", headers=headers)
    assert me.json()["role"] == "ENCODER"


def test_encoder_cannot_manage_projects_users_or_approve(client, login, project_setup):
    admin, _ = login("admin1", "ADMIN")
    enc, _ = login("enc1", "ENCODER")
    project, _ = project_setup(admin)

    assert client.post("/api/projects", headers=enc, json={
        "project_code": "X-1", "title": "Nope", "start_date": "2026-01-01", "end_date": "2026-02-01",
    }).status_code == 403
    assert client.post("/api/users", headers=enc, json={
        "username": "zzz", "full_name": "Z", "password": "password123",
    }).status_code == 403
    assert client.post(f"/api/projects/{project['id']}/line-items", headers=enc, json={
        "item_code": "CO", "category_name": "Equipment", "dost_allotment": "1", "citu_allotment": "0",
    }).status_code == 403
    assert client.get("/api/approvals", headers=enc).status_code == 403
    assert client.get("/api/activity-logs", headers=enc).status_code == 403
    # Encoders can still read projects and budgets
    assert client.get(f"/api/projects/{project['id']}/line-items", headers=enc).status_code == 200


def test_approver_cannot_encode_or_manage_users(client, login, project_setup, payload):
    admin, _ = login("admin1", "ADMIN")
    appr, _ = login("appr1", "APPROVER")
    project, items = project_setup(admin)
    body = payload(project["id"], [{"funding_source": "DOST_REIMBURSABLE", "line_item_id": items[0]["id"], "amount": "100.00"}], "100.00")
    assert client.post("/api/expenses", headers=appr, json=body).status_code == 403
    assert client.post("/api/users", headers=appr, json={"username": "u2", "full_name": "U", "password": "password123"}).status_code == 403
    # Project Head may edit the line-item budget (UC-1.1 actor)
    res = client.put(f"/api/projects/{project['id']}/line-items/{items[0]['id']}", headers=appr,
                     json={"dost_allotment": "12000.00", "citu_allotment": "5000.00"})
    assert res.status_code == 200


def test_admin_creates_user_with_role_and_changes_it(client, login, db_session):
    admin, admin_user = login("admin1", "ADMIN")
    res = client.post("/api/users", headers=admin, json={
        "username": "head1", "full_name": "Project Head", "password": "password123", "role": "APPROVER",
    })
    assert res.status_code == 201
    assert res.json()["role"] == "APPROVER"
    uid = res.json()["id"]

    res = client.put(f"/api/users/{uid}/role", headers=admin, json={"role": "ENCODER"})
    assert res.status_code == 200 and res.json()["role"] == "ENCODER"
    logs = [l for l in ActivityLogRepository.get_by_entity(db_session, "users", uid) if l.action_type == "USER_ROLE_CHANGED"]
    assert len(logs) == 1 and logs[0].user_id == admin_user.id

    assert client.put(f"/api/users/{uid}/role", headers=admin, json={"role": "SUPERUSER"}).status_code == 422


def test_last_admin_cannot_be_demoted_or_deactivated(client, login, create_user):
    admin, admin_user = login("admin1", "ADMIN")
    create_user("enc_a", "ENCODER")
    res = client.put(f"/api/users/{admin_user.id}/role", headers=admin, json={"role": "ENCODER"})
    assert res.status_code == 400
    assert "last active administrator" in res.json()["detail"]

    admin2 = create_user("admin2", "ADMIN")
    # With two admins, one can be deactivated, but then the other is the last
    assert client.post(f"/api/users/{admin2.id}/deactivate", headers=admin).status_code == 200
    res = client.put(f"/api/users/{admin_user.id}/role", headers=admin, json={"role": "APPROVER"})
    assert res.status_code == 400
