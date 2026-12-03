from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db import get_session
from app.main import app


class WorkingSession:
    def execute(self, statement):
        return None


class BrokenSession:
    def execute(self, statement):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def client_with(session) -> TestClient:
    app.dependency_overrides[get_session] = lambda: session
    return TestClient(app)


def teardown_function():
    app.dependency_overrides.clear()


def test_health_reports_ok_when_database_answers():
    response = client_with(WorkingSession()).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_reports_unavailable_when_database_fails():
    response = client_with(BrokenSession()).get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
