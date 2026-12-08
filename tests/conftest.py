import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_db(client: TestClient) -> None:
    with app.state.pool.connection() as conn:
        with conn.transaction():
            conn.execute("TRUNCATE TABLE call_events, calls;")
