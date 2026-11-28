from __future__ import annotations

import socket
import threading
import time

import pytest
import uvicorn
from tests.conftest import loaded_seeded_config

from observatory.api.app import create_app
from observatory.build import build_study


@pytest.fixture(scope="module")
def running_api(tmp_path_factory):
    config, _ = loaded_seeded_config(tmp_path_factory.mktemp("remote-api"))
    build_study(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(config),
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("Remote API test server did not start")
    yield config, f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)
