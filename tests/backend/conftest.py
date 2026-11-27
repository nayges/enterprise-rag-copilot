import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://rag:rag_local_dev@localhost:5433/rag_test")
# Real Qdrant server when TEST_QDRANT_URL is set (CI service / local binary), embedded in-memory Qdrant otherwise.
os.environ["QDRANT_URL"] = os.environ.get("TEST_QDRANT_URL", "")
os.environ["QDRANT_PATH"] = ":memory:"
os.environ["QDRANT_COLLECTION"] = "rag_chunks_test"
os.environ["APP_MODE"] = "demo"
os.environ["SAMPLE_DATA_DIR"] = str(ROOT / "sample-data")
os.environ["LLM_PROVIDER"] = "extractive"
os.environ["LLM_API_KEY"] = ""
os.environ["EMBEDDINGS_PROVIDER"] = "hashing"
os.environ["RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["AUTO_MIGRATE"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db, deps  # noqa: E402
from app.config import get_settings  # noqa: E402

EMP = {"X-Demo-User": "alex.employee@lakeshore.example"}
HR = {"X-Demo-User": "priya.hr@lakeshore.example"}
FIN = {"X-Demo-User": "sam.finance@lakeshore.example"}
ENG = {"X-Demo-User": "jordan.eng@lakeshore.example"}
ADMIN = {"X-Demo-User": "kim.admin@lakeshore.example"}


def _fresh_schema():
    engine = db.get_engine()
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))


def reseed():
    from scripts.seed import seed

    return seed(reset=True)


@pytest.fixture(scope="session", autouse=True)
def _database():
    get_settings.cache_clear()
    db.reset_engine()
    deps.reset()
    _fresh_schema()
    reseed()
    yield
    db.reset_engine()


@pytest.fixture
def seeded():
    """Reset to the pristine seeded corpus (use in tests that mutate documents/ACLs)."""
    reseed()
    yield
    reseed()


@pytest.fixture
def client():
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def session():
    s = next(db.get_session())
    yield s
    s.close()
