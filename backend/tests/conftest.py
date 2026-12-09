import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import settings
from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.models.user import User
from backend.app.core.security import hash_password
from backend.app.repositories.user_repository import UserRepository

# Safeguard: tests delete every row before each test, so they must never touch the
# database configured in .env (local liquidio.db or the hosted Supabase database).
# They use TEST_DATABASE_URL when it is set explicitly, otherwise a throwaway SQLite file.
_explicit_test_url = os.environ.get("TEST_DATABASE_URL")
if _explicit_test_url:
    settings.DATABASE_URL = type(settings)._normalize_database_url(_explicit_test_url)
else:
    test_db_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "liquidio_test_standalone.db"))
    settings.DATABASE_URL = f"sqlite:///{test_db_path}"

# Ensure a throwaway test secret is used
if not os.environ.get("JWT_SECRET") or os.environ.get("JWT_SECRET") == "supersecret-liquidio-dost-jwt-key-2026-citu":
    settings.JWT_SECRET = "test-throwaway-jwt-secret-liquidio-2026"

connect_args = {}
if "sqlite" in settings.DATABASE_URL:
    connect_args = {"check_same_thread": False}

test_engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

@pytest.fixture(scope="session", autouse=True)
def prepare_test_database():
    """Ensure schema is in place on test database."""
    standalone = "liquidio_test_standalone.db" in settings.DATABASE_URL
    if standalone:
        # A file left over from an earlier run may have an outdated schema
        # (create_all does not add new columns), so rebuild it from scratch.
        Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield
    # Close pooled connections so Windows releases the file lock before removal.
    test_engine.dispose()
    if standalone:
        db_file = settings.DATABASE_URL.replace("sqlite:///", "")
        if os.path.exists(db_file):
            try:
                os.remove(db_file)
            except OSError:
                pass

@pytest.fixture
def db_session():
    """Provides a fresh, isolated database session per test and cleans tables."""
    session = TestingSessionLocal()
    # Clean all records so each test executes in a clean slate
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(table.delete())
    session.commit()

    try:
        yield session
    finally:
        session.close()

@pytest.fixture
def client(db_session):
    """FastAPI TestClient with get_db dependency overridden to test db_session."""
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)

@pytest.fixture
def create_user(db_session):
    """Helper fixture to create test users."""
    def _create(username: str, role: str, raw_password: str = "password123") -> User:
        user = User(
            username=username,
            password_hash=hash_password(raw_password),
            full_name=f"Test {username.capitalize()}",
            role=role,
            email=f"{username}@cit.edu",
            is_active=True
        )
        return UserRepository.create(db_session, user)
    return _create


# ------------------------------------------------------------------------------
# Shared helpers for the feature tests
# ------------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Receipts go to a temp folder; OCR and Drive are off unless a test turns them on."""
    monkeypatch.setattr(settings, "LOCAL_STORAGE_DIR", str(tmp_path / "receipts"))
    monkeypatch.setattr(settings, "STORAGE_MODE", "local")
    monkeypatch.setattr(settings, "OCR_ENGINE", "none")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    yield


@pytest.fixture
def login(client, create_user):
    """Create a user with a role and return its Authorization header."""
    def _login(username: str, role: str = "ADMIN", password: str = "password123"):
        user = create_user(username, role, password)
        res = client.post("/api/auth/login", json={"username": username, "password": password})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['access_token']}"}, user
    return _login


@pytest.fixture
def project_setup(client):
    """Create a project (2026) with two line items; returns (project, [item_a, item_b])."""
    def _setup(headers, code="DOST-T-01", items=None):
        res = client.post("/api/projects", headers=headers, json={
            "project_code": code,
            "title": "Test Research Project",
            "funding_agency": "DOST",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "total_dost_budget": "100000.00",
            "total_citu_budget": "50000.00",
        })
        assert res.status_code == 201, res.text
        project = res.json()
        created = []
        for code_, name, dost, citu in items or [
            ("MOOE-01", "Supplies and Materials", "10000.00", "5000.00"),
            ("MOOE-02", "Travelling Expenses", "8000.00", "2000.00"),
        ]:
            r = client.post(f"/api/projects/{project['id']}/line-items", headers=headers, json={
                "item_code": code_, "category_name": name, "dost_allotment": dost, "citu_allotment": citu,
            })
            assert r.status_code == 201, r.text
            created.append(r.json()["line_item"])
        return project, created
    return _setup


def expense_payload(project_id, splits, total, **overrides):
    """Build a POST /api/expenses body with sensible compliant defaults."""
    body = {
        "project_id": project_id,
        "expense_date": "2026-05-10",
        "vendor_name": "Cebu Office Depot",
        "vendor_tin": "123-456-789-000",
        "vendor_address": "Osmena Blvd, Cebu City",
        "payor_name": "CIT-U",
        "total_amount": total,
        "description": "Bond paper",
        "or_number": "OR-1001",
        "splits": splits,
    }
    body.update(overrides)
    return body


@pytest.fixture
def payload():
    return expense_payload


@pytest.fixture(autouse=True)
def clear_login_throttle():
    from backend.app.services.auth_service import reset_login_throttle
    reset_login_throttle()
    yield
    reset_login_throttle()
