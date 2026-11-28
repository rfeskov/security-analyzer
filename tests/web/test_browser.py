from __future__ import annotations

import re
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import Browser, sync_playwright
from tests.conftest import loaded_seeded_config

from observatory.api.app import create_app
from observatory.build import build_study


@pytest.fixture(scope="module")
def server_url(tmp_path_factory):
    config, _ = loaded_seeded_config(tmp_path_factory.mktemp("browser"))
    build_study(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    app = create_app(config)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("Uvicorn did not start")
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(headless=True)
        yield instance
        instance.close()


def test_project_to_vulnerability_to_evidence(server_url, browser: Browser):
    page = browser.new_page()
    page.goto(server_url)
    assert page.get_by_role("heading", name="Безопасность и сопровождение OSS").is_visible()
    page.locator(".data-table tbody th a").first.click()
    assert page.get_by_role("heading", name="demo", exact=True).is_visible()
    page.locator(".vulnerability-title a").first.click()
    assert page.get_by_role("heading", name="CVE-2024-0001", exact=True).is_visible()
    assert page.get_by_text("Исправление было доступно до публикации", exact=True).is_visible()
    assert page.get_by_text("За 2 ч до публикации GHSA", exact=True).is_visible()
    evidence = page.locator(".evidence-item a")
    assert evidence.count() >= 3
    assert evidence.first.is_visible()
    evidence_urls = [evidence.nth(index).get_attribute("href") for index in range(evidence.count())]
    assert any("api.github.com/advisories" in url for url in evidence_urls)
    page.close()


def test_htmx_filter_chart_and_parquet_download(server_url, browser: Browser):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(server_url)
    page.wait_for_selector(".js-plotly-plot")
    assert not errors
    page.goto(server_url + "/snapshots/latest/projects")
    page.locator("#search").fill("no-such-project")
    page.get_by_role("button", name="Применить").click()
    page.wait_for_selector(".empty-state")
    assert "no-such-project" in page.url
    page.get_by_role("link", name="Сбросить").click()
    page.wait_for_selector(".data-table tbody tr")
    page.get_by_role("link", name="Snapshot", exact=True).click()
    assert page.get_by_text("passed_with_warnings", exact=True).is_visible()
    with page.expect_download() as download_info:
        page.get_by_role("link", name=re.compile("fix_observations.parquet")).click()
    assert download_info.value.suggested_filename == "fix_observations.parquet"
    page.close()


def test_mobile_layout_and_keyboard_navigation(server_url, browser: Browser):
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(server_url + "/snapshots/latest/projects/demo")
    assert page.locator("html").get_attribute("lang") == "ru"
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.keyboard.press("Tab")
    assert page.locator(".skip-link").is_visible()
    page.goto(server_url + "/snapshots/latest/vulnerabilities/CVE-2024-0001")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert page.locator("main").is_visible()
    page.close()
