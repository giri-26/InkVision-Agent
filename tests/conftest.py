import pytest
from app import create_app
from config import Config
from pathlib import Path
import tempfile

class TestConfig(Config):
    TESTING = True
    MAX_UPLOAD_BYTES = 2 * 1024 * 1024

@pytest.fixture()
def app(tmp_path, monkeypatch):
    class LocalConfig(TestConfig):
        UPLOAD_DIR = tmp_path / "uploads"
        PROCESSED_DIR = tmp_path / "processed"
    application = create_app(LocalConfig)
    yield application

@pytest.fixture()
def client(app):
    return app.test_client()
