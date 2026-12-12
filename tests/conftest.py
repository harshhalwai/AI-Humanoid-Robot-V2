"""Pytest fixtures providing isolated database, temp audio storage, and TestClient."""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Add backend/ to sys.path so `import app` resolves cleanly
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(scope="session")
def test_app(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("db") / "test_robot_v2.db"
    audio_dir = tmp_path_factory.mktemp("audio")

    os.environ["ENVIRONMENT"] = "testing"
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["AUDIO_TEMP_DIR"] = str(audio_dir)
    os.environ["DEVICE_AUTH_SECRET"] = "test-device-secret-key-123456"
    os.environ["ADMIN_USERNAME"] = "testadmin"
    os.environ["ADMIN_PASSWORD"] = "testpass123"
    os.environ["DASHBOARD_API_KEY"] = "test-dash-key-xyz"

    from app.config import get_settings

    get_settings.cache_clear()

    from app.database import Base, engine
    from app.main import create_app

    Base.metadata.create_all(bind=engine)
    app = create_app()
    with TestClient(app) as client:
        yield app, client


@pytest.fixture()
def client(test_app):
    _, test_client = test_app
    return test_client


@pytest.fixture()
def dash_headers(client):
    resp = client.post(
        "/api/auth/login",
        json={"username": "testadmin", "password": "testpass123"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
