import os
import socket
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import sync_playwright

# The same Products and prices as in the other tests.
from tests.conftest import el_badr, maintainer, sold_as  # noqa: F401

WEBSITE = Path(__file__).resolve().parents[2] / "website"


@pytest.fixture
def browser():
    """Ask for it after anything that crawls: neither works while the other's event loop runs."""
    with sync_playwright() as playwright:
        # Playwright's own Chromium, unless told to use an installed browser such as "chrome".
        browser = playwright.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL"))
        yield browser
        browser.close()


@pytest.fixture(scope="session")
def built_website(tmp_path_factory):
    folder = tmp_path_factory.mktemp("website")
    subprocess.run(["npx", "vite", "build", "--outDir", folder], cwd=WEBSITE, check=True)
    return folder


@pytest.fixture
def website(built_website, live_server):
    """The address of the website, which gets its data from the test's own backend."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    address = f"http://localhost:{port}"
    vite = WEBSITE / "node_modules/vite/bin/vite.js"
    # Run without npx, so that stopping it leaves nothing behind.
    server = subprocess.Popen(
        ["node", vite, "preview", "--outDir", built_website]
        + ["--host", "localhost", "--port", str(port), "--strictPort"],
        cwd=WEBSITE,
        env=os.environ | {"API_ORIGIN": live_server.url},
    )
    try:
        wait_for(address, server)
        yield address
    finally:
        server.terminate()
        server.wait(timeout=10)


def wait_for(address, server):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        assert server.poll() is None, "The website did not start."
        try:
            urlopen(address, timeout=2).close()
            return
        except URLError:
            time.sleep(0.1)
    raise TimeoutError(f"Nothing answered at {address}")
