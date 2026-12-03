from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator

import pytest

os.environ.setdefault("SESSION_SECRET", "test-session-secret-0123456789abcdef0123456789")
# Tests never touch the development database: they use <db>_test, created and migrated on demand.
_BASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://wiretrace:wiretrace@127.0.0.1:5442/wiretrace")
_TEST_URL = os.environ.get("TEST_DATABASE_URL") or _BASE_URL.rsplit("/", 1)[0] + "/" + _BASE_URL.rsplit("/", 1)[1] + "_test"
os.environ["DATABASE_URL"] = _TEST_URL
os.environ.setdefault("WIRETRACE_MODE", "local")
os.environ["WIRETRACE_HOME"] = tempfile.mkdtemp(prefix="wiretrace-test-home-")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from wiretrace_api.app import create_app  # noqa: E402
from wiretrace_api.db import get_engine  # noqa: E402
from wiretrace_api.ratelimit import reset  # noqa: E402


def _prepare_test_database() -> bool:
    """Recreate the test database and build it with the real migrations, from empty."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine

    admin_url, name = _TEST_URL.rsplit("/", 1)
    try:
        admin = create_engine(admin_url + "/postgres", isolation_level="AUTOCOMMIT")
        with admin.connect() as conn:
            conn.execute(text(f'drop database if exists "{name}" with (force)'))
            conn.execute(text(f'create database "{name}"'))
        admin.dispose()
        command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
        with get_engine().connect() as conn:
            conn.execute(text("select published_at from investigations limit 1"))
        return True
    except Exception:  # noqa: BLE001 - any failure means the suite cannot run here
        return False


@pytest.fixture(scope="session")
def app():  # type: ignore[no-untyped-def]
    if not _prepare_test_database():
        pytest.skip("PostgreSQL with migrations applied is required (docker compose up -d db; alembic upgrade head)")
    return create_app()


@pytest.fixture
def client(app) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    reset()
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000)) as c:
        yield c


class Session:
    def __init__(self, client: TestClient, csrf: str) -> None:
        self.client = client
        self.csrf = csrf

    def post(self, path: str, json: object | None = None, **kw):  # type: ignore[no-untyped-def]
        return self.client.post(f"/api/v1{path}", json=json, headers={"x-csrf-token": self.csrf, **kw.pop("headers", {})},
                                **kw)

    def patch(self, path: str, json: object | None = None):  # type: ignore[no-untyped-def]
        return self.client.patch(f"/api/v1{path}", json=json, headers={"x-csrf-token": self.csrf})

    def get(self, path: str, **kw):  # type: ignore[no-untyped-def]
        return self.client.get(f"/api/v1{path}", **kw)


@pytest.fixture
def local(client: TestClient) -> Session:
    data = client.post("/api/v1/sessions/local").json()["data"]
    return Session(client, data["csrf_token"])
