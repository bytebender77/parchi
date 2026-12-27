import pytest
from fastapi.testclient import TestClient

from parchi import db, seed


@pytest.fixture
def where(tmp_path, monkeypatch):
    path = str(tmp_path / "test.db")
    monkeypatch.setenv("PARCHI_DB", path)
    for name in ("LLM_BASE_URL", "LLM_MODEL", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    return path


@pytest.fixture
def con(where):
    c = db.connect(where)
    seed.fill(c)
    yield c
    c.close()


@pytest.fixture
def web(con):
    from parchi.app import app
    with TestClient(app) as client:
        yield client
