from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(ROOT / "apps"))

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-use-32chars")
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./data/test.db"
os.environ["DATABASE_URL_SYNC"] = "sqlite:///./data/test.db"
os.environ["OBJECT_STORAGE_PROVIDER"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = "./data/test-store"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["EMBEDDING_PROVIDER"] = "local"
os.environ["AUTH_LOCAL_ENABLED"] = "true"
os.environ["RATE_LIMIT_PER_MINUTE"] = "10000"

from engineering_copilot.config import reset_settings_cache  # noqa: E402

reset_settings_cache()


@pytest.fixture(scope="session")
def engine():
    Path("data").mkdir(exist_ok=True)
    from engineering_copilot.db.base import Base
    from engineering_copilot.db.session import get_sync_engine, reset_engines
    import engineering_copilot.models  # noqa: F401

    reset_engines()
    eng = get_sync_engine()
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    reset_engines()


@pytest.fixture(scope="session")
def session(engine):
    from engineering_copilot.db.session import get_sync_session_factory

    s = get_sync_session_factory()()
    try:
        yield s
        s.commit()
    finally:
        s.close()


@pytest.fixture(scope="session")
def seeded(session):
    from scripts.seed import seed_all

    ids = seed_all(session)
    session.commit()
    return ids


@pytest.fixture(scope="session")
def client(engine, seeded):
    from fastapi.testclient import TestClient
    from apps.api.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_headers(client):
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "emma.reed@helios.example", "password": "ChangeMe!Engineering1", "organization_slug": "helios"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def atlas_headers(client):
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "eng@atlas.example", "password": "ChangeMe!Engineering1", "organization_slug": "atlas"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}
