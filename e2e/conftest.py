"""Isolated Uvicorn and Chromium fixtures for end-to-end tests."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest

from backend.app.transaction_generator import write_transactions_csv


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _available_port() -> int:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


@pytest.fixture(scope="session")
def live_demo_url(tmp_path_factory) -> Iterator[str]:
    source_path = write_transactions_csv(
        tmp_path_factory.mktemp("e2e-data") / "transactions_1000.csv",
        count=1_000,
        seed=42,
    )
    port = _available_port()
    environment = os.environ.copy()
    environment.update(
        {
            "TIP_ENVIRONMENT": "test",
            "TIP_RATE_LIMIT_REQUESTS": "1000",
            "TIP_EXPORT_RATE_LIMIT_REQUESTS": "100",
            "TIP_LOG_LEVEL": "WARNING",
        }
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "web.cli",
            "--csv",
            str(source_path),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 30
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                output = process.communicate(timeout=5)[0]
                pytest.fail(f"demo server stopped during startup: {output[-2_000:]}")
            try:
                with urlopen(f"{base_url}/health/ready", timeout=1) as response:
                    if response.status == 200:
                        break
            except (URLError, TimeoutError):
                time.sleep(0.1)
        else:
            pytest.fail("demo server did not become ready within 30 seconds")
        yield base_url
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


@pytest.fixture(scope="session")
def chromium_browser():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as runtime:
        try:
            browser = runtime.chromium.launch(headless=True)
        except playwright.Error as error:
            if "Executable doesn't exist" in str(error):
                pytest.skip(
                    "Playwright Chromium is not installed; run "
                    "'python -m playwright install chromium'"
                )
            raise
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture()
def page(chromium_browser):
    context = chromium_browser.new_context(
        accept_downloads=True,
        viewport={"width": 1_280, "height": 900},
    )
    page = context.new_page()
    try:
        yield page
    finally:
        context.close()
