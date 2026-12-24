"""Obrada grešaka i granice zahteva (OWASP A10 i A06, rizici R12, R17 i R18 iz docs/bezbednost.md)."""

import asyncio
import json
import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.db import get_session
from app.limits import BodyLimit, RateLimiter
from app.main import app
from app.models import Room, Teacher

SECRET = "lozinka-baze-u-poruci-greske"
# Trag interne greške koji odgovor ne sme da sadrži.
LEAKS = [SECRET, "Traceback", "sqlalchemy", "psycopg", "duplicate key", "uq_", 'File "']

NEW_TEACHER = {"first_name": "Nikola", "last_name": "Nikolic", "email": "nnikolic@example.edu", "title": "teacher"}


class FailingSession:
    """Sesija čiji svaki upit pada sa zadatom greškom."""

    def __init__(self, error: Exception):
        self.error = error

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise self.error

        return fail


@pytest.fixture
def failing_client():
    """Klijent čija baza pada. Greška servera se vraća kao odgovor, kao pravom klijentu."""

    def make(error: Exception) -> TestClient:
        app.dependency_overrides[get_session] = lambda: FailingSession(error)
        return TestClient(app, raise_server_exceptions=False)

    yield make
    app.dependency_overrides.clear()


def leaks(text: str) -> list[str]:
    return [leak for leak in LEAKS if leak in text]


# Neočekivana greška


def test_unexpected_error_returns_a_general_message_and_logs_the_details(failing_client, caplog):
    client = failing_client(RuntimeError(SECRET))

    with caplog.at_level(logging.ERROR, logger="app.api.errors"):
        response = client.get("/api/teachers")

    assert response.status_code == 500
    assert response.json() == {"detail": "Došlo je do greške na serveru. Pokušajte ponovo."}
    assert leaks(response.text) == []
    logged = caplog.records[-1]
    assert "GET /api/teachers" in logged.getMessage()
    assert SECRET in str(logged.exc_info[1])


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/teachers", None),
        ("get", "/api/semesters/1/schedule", None),
        ("post", "/api/teachers", NEW_TEACHER),
        ("delete", "/api/rooms/1", None),
        ("get", "/api/change-logs", None),
    ],
)
def test_unavailable_database_returns_503_without_details(failing_client, method, path, body):
    client = failing_client(OperationalError("SELECT 1", {}, Exception(f"connection refused {SECRET}")))

    response = client.request(method, path, json=body)

    assert response.status_code == 503
    assert response.json() == {"detail": "Baza trenutno nije dostupna. Pokušajte ponovo za koji trenutak."}
    assert response.headers["retry-after"] == "5"
    assert leaks(response.text) == []


# Sukob u bazi koji prođe proveru


@pytest.mark.usefixtures("imported")
def test_duplicate_that_slips_past_the_check_is_a_conflict(client, session, monkeypatch):
    """Dva istovremena unosa oba prođu proveru. Drugi odbija baza, a korisnik dobija 409, ne 500."""
    monkeypatch.setattr("app.api.teachers.check_email_is_free", lambda *args, **kwargs: None)
    assert client.post("/api/teachers", json=NEW_TEACHER).status_code == 201
    teachers = session.scalar(select(func.count()).select_from(Teacher))

    response = client.post("/api/teachers", json={**NEW_TEACHER, "last_name": "Drugi"})
    session.rollback()

    assert response.status_code == 409
    assert response.json()["can_confirm"] is False
    assert "već postoji" in response.json()["detail"]
    assert leaks(response.text) == []
    assert session.scalar(select(func.count()).select_from(Teacher)) == teachers


def test_duplicate_room_that_slips_past_the_check_is_a_conflict(client, session, monkeypatch):
    monkeypatch.setattr("app.api.rooms.check_name_is_free", lambda *args, **kwargs: None)
    assert client.post("/api/rooms", json={"name": "U1"}).status_code == 201

    response = client.post("/api/rooms", json={"name": "U1"})
    session.rollback()

    assert response.status_code == 409
    assert leaks(response.text) == []
    assert session.scalar(select(func.count()).select_from(Room)) == 1


# Neispravan zahtev


@pytest.mark.parametrize(
    "options",
    [
        {"content": "{", "headers": {"content-type": "application/json"}},
        {"content": "nije json", "headers": {"content-type": "application/json"}},
        {"content": "[]", "headers": {"content-type": "application/json"}},
        {"content": "first_name=Nikola", "headers": {"content-type": "application/x-www-form-urlencoded"}},
        {"json": None},
        {"json": {"first_name": {"ugnjezdeno": True}, "last_name": [], "title": 5}},
    ],
)
def test_malformed_request_is_refused_without_details(client, options):
    response = client.post("/api/teachers", **options)

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/json"
    assert leaks(response.text) == []


# Veličina zahteva


def test_request_over_the_size_limit_is_refused(client, session, monkeypatch):
    monkeypatch.setattr(settings, "max_request_bytes", 300)
    huge = {**NEW_TEACHER, "first_name": "x" * 1000}

    response = client.post("/api/teachers", json=huge)

    assert response.status_code == 413
    assert response.json() == {"detail": "Zahtev je prevelik."}
    assert session.scalar(select(func.count()).select_from(Teacher)) == 0


def test_request_within_the_size_limit_passes(client, monkeypatch):
    body = json.dumps(NEW_TEACHER).encode()
    monkeypatch.setattr(settings, "max_request_bytes", len(body))

    response = client.post("/api/teachers", content=body, headers={"content-type": "application/json"})

    assert response.status_code == 201


def test_default_size_limit_refuses_a_request_of_two_megabytes(client):
    response = client.post("/api/rooms", json={"name": "U1", "equipment": ["x" * 2_000_000]})

    assert response.status_code == 413


def run_body_limit(chunks: list[bytes], limit: int, headers: list[tuple[bytes, bytes]] | None = None):
    """Šalje telo u delovima kroz BodyLimit. Vraća status odgovora i broj bajtova koje je aplikacija pročitala."""
    read = 0
    sent: list[dict] = []
    pending = [
        {"type": "http.request", "body": chunk, "more_body": index < len(chunks) - 1}
        for index, chunk in enumerate(chunks)
    ]

    async def inner(scope, receive, send):
        nonlocal read
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                raise RuntimeError("klijent je prekinuo vezu")
            read += len(message["body"])
            if not message["more_body"]:
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return pending.pop(0)

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/", "headers": headers or []}
    asyncio.run(BodyLimit(inner, limit)(scope, receive, send))
    return sent[0]["status"], read


def test_unannounced_body_is_counted_as_it_arrives():
    """Telo bez najavljene veličine se prekida čim pređe granicu i ne čita se do kraja."""
    status, read = run_body_limit([b"x" * 60, b"x" * 60, b"x" * 60, b"x" * 60], limit=100)

    assert status == 413
    assert read == 60


def test_unannounced_body_within_the_limit_passes():
    assert run_body_limit([b"x" * 40, b"x" * 60], limit=100) == (200, 100)


def test_announced_size_is_refused_before_reading():
    status, read = run_body_limit([b"x" * 500], limit=100, headers=[(b"content-length", b"500")])

    assert (status, read) == (413, 0)


# Broj zahteva


def test_schedule_requests_over_the_limit_get_429(client, monkeypatch):
    monkeypatch.setattr(settings, "schedule_rate_limit", 3)

    statuses = [client.get("/api/semesters/999/schedule").status_code for _ in range(5)]
    refused = client.get("/api/semesters/999/schedule")

    assert statuses == [404, 404, 404, 429, 429]
    assert refused.json()["detail"].startswith("Previše zahteva.")
    assert 1 <= int(refused.headers["retry-after"]) <= settings.rate_limit_window_seconds
    assert client.get("/api/teachers").status_code == 200


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limit_is_counted_per_client_and_per_name():
    limiter = RateLimiter(Clock())

    assert [limiter.hit("schedule", "10.0.0.1", 2, 60) for _ in range(3)] == [None, None, 60]
    assert limiter.hit("schedule", "10.0.0.2", 2, 60) is None
    assert limiter.hit("login", "10.0.0.1", 2, 60) is None


def test_limit_is_lifted_when_the_window_passes():
    clock = Clock()
    limiter = RateLimiter(clock)
    for _ in range(2):
        limiter.hit("schedule", "10.0.0.1", 2, 60)

    clock.now += 45
    assert limiter.hit("schedule", "10.0.0.1", 2, 60) == 15
    clock.now += 15
    assert limiter.hit("schedule", "10.0.0.1", 2, 60) is None


def test_many_clients_do_not_fill_the_memory():
    clock = Clock()
    limiter = RateLimiter(clock)
    limiter.MAX_KEYS = 100
    for number in range(100):
        limiter.hit("schedule", f"10.0.0.{number}", 2, 60)

    clock.now += 61
    limiter.hit("schedule", "10.0.1.1", 2, 60)

    assert len(limiter.windows) == 1
