import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
_test_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{_test_dir.name}/visualec.db"
os.environ["ESP32_BASE_URL"] = "http://127.0.0.1:1"
os.environ["EDGE_DEVICE_TOKEN"] = "test-device-only"
os.environ["AUTO_START_CAMERA"] = "false"


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    from app.database import Base, engine
    from app.config import get_settings
    get_settings.cache_clear()
    Base.metadata.drop_all(engine)
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000)) as test_client:
        yield test_client
    engine.dispose()
