from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from observatory.saas.api import create_saas_app


@pytest.fixture
def client(tmp_path):
    app = create_saas_app(tmp_path / "saas.sqlite", initialize=True)
    with TestClient(app) as test_client:
        yield test_client
    app.state.saas_engine.dispose()


def auth(tenant: str) -> dict[str, str]:
    return {"Authorization": f"Bearer test-token-{tenant[-1]}"}
