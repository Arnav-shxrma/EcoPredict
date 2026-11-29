import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture(scope="session")
def client():
    return TestClient(main.app)


@pytest.fixture(scope="session")
def store():
    return main.store
