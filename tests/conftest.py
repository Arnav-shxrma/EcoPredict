import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture(scope="session")
def client():
    return TestClient(main.app)


@pytest.fixture(scope="session")
def df():
    return main.df_data


@pytest.fixture(scope="session")
def metadata():
    return main.metadata
