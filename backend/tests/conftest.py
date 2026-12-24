"""Zajednička priprema za testove koji traže bazu.

Testovi koriste posebnu PostgreSQL bazu (test_database_url). Ona se pravi iznova
na početku pokretanja, i to migracijama, tako da se testiraju i same migracije.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.importing.json_reader import read_allocation_json
from app.importing.loader import load
from app.limits import limiter
from app.main import app

SAMPLE_FILE = Path(__file__).parent / "data" / "raspodela_primer.json"


def alembic_config(database_url: str) -> Config:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    """Pravi praznu test bazu i vraća njenu adresu."""
    url = make_url(settings.test_database_url)
    assert url.database != make_url(settings.database_url).database, "Test baza ne sme da bude radna baza."

    admin_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin_engine.dispose()

    return url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    """Baza sa primenjenim svim migracijama."""
    command.upgrade(alembic_config(database_url), "head")
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Sesija čije se izmene poništavaju na kraju testa."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """API klijent koji radi nad sesijom testa."""
    app.dependency_overrides[get_session] = lambda: session
    limiter.reset()
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def imported(session: Session) -> Session:
    """Baza u koju je uvezen izmišljeni primer raspodele."""
    load(session, read_allocation_json(SAMPLE_FILE), "2026/27")
    return session
