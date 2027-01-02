"""The live site's settings, with the server that runs there."""

import http.client
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import urlencode

import pytest

from .deployed import BACKEND, PRODUCTION, empty_database, manage, managed

HOST = "parts.example.com"


@pytest.fixture(scope="module")
def request_site():
    with empty_database() as database, socket.socket() as free:
        managed("migrate", POSTGRES_DB=database)
        managed(
            "createsuperuser",
            "--noinput",
            "--username=maintainer",
            "--email=maintainer@example.com",
            POSTGRES_DB=database,
            DJANGO_SUPERUSER_PASSWORD="secret",
        )
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        environment = PRODUCTION | {"RENDER_EXTERNAL_HOSTNAME": HOST, "POSTGRES_DB": database}
        server = subprocess.Popen(
            [sys.executable, "-m", "gunicorn", "config.wsgi", f"--bind=127.0.0.1:{port}"],
            cwd=BACKEND,
            env=os.environ | environment,
        )

        def request(path, method="GET", body=None, scheme="https", **headers):
            """What the host passes on, after receiving it over `scheme`."""
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            headers = {"Host": HOST, "X-Forwarded-Proto": scheme} | headers
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            response.text = response.read().decode()
            return response

        try:
            wait_for(port, server)
            yield request
        finally:
            server.terminate()
            server.wait(timeout=10)


def wait_for(port, server):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        assert server.poll() is None, "The server did not start."
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError("The server did not answer.")


def test_http_is_redirected_to_https(request_site):
    response = request_site("/admin/login/", scheme="http")

    assert response.status == 301
    assert response.headers["Location"] == f"https://{HOST}/admin/login/"


def test_login_cookies_are_only_sent_over_https(request_site):
    page = request_site("/admin/login/")
    [token] = re.findall(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
    form = {"username": "maintainer", "password": "secret", "csrfmiddlewaretoken": token}
    response = request_site(
        "/admin/login/?next=/admin/",
        method="POST",
        body=urlencode(form),
        Cookie=page.headers["Set-Cookie"].split(";")[0],
        Origin=f"https://{HOST}",
        **{"Content-Type": "application/x-www-form-urlencoded"},
    )

    assert response.status == 302
    cookies = page.headers.get_all("Set-Cookie") + response.headers.get_all("Set-Cookie")
    assert {cookie.split("=")[0] for cookie in cookies} == {"csrftoken", "sessionid"}
    assert all("; Secure" in cookie for cookie in cookies)


def test_the_public_api_answers_over_https(request_site):
    response = request_site("/api/products?category=cpu")

    assert response.status == 200
    assert "max-age=" in response.headers["Strict-Transport-Security"]


def test_other_addresses_are_refused(request_site):
    assert request_site("/api/products?category=cpu", Host="evil.example.com").status == 400


@pytest.mark.parametrize(
    ("unsafe", "reason"),
    [
        ({"DJANGO_SECRET_KEY": "local-development-only"}, "DJANGO_SECRET_KEY"),
        ({"DJANGO_ALLOWED_HOSTS": "*"}, "DJANGO_ALLOWED_HOSTS"),
        ({"DATABASE_URL": "postgresql://me:hidden@db.example.com/x?sslmode=disable"}, "sslmode"),
        ({"DATABASE_URL": "postgresql://me:hidden@db.example.com:port:/x?nonsense"}, "address"),
    ],
)
def test_unsafe_settings_are_refused(unsafe, reason):
    refused = manage("check", **PRODUCTION | unsafe)

    assert refused.returncode != 0
    assert "ImproperlyConfigured" in refused.stderr
    assert reason in refused.stderr
    assert "hidden" not in refused.stderr


def test_the_database_address_is_read_from_one_setting():
    url = "postgresql://me:p%40ss@db.example.com/parts?channel_binding=require"
    code = "from django.conf import settings; print(settings.DATABASES['default'])"
    shown = managed("shell", "-v0", "-c", code, **PRODUCTION, DATABASE_URL=url)

    assert "'HOST': 'db.example.com'" in shown
    assert "'PASSWORD': 'p@ss'" in shown
    assert "'NAME': 'parts'" in shown
    # Encrypted, although the address does not ask for it.
    assert "'sslmode': 'require'" in shown
    assert "'channel_binding': 'require'" in shown
