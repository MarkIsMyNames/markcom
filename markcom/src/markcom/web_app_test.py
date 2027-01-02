import json
import os
import socket
import sys
from datetime import timedelta

import httpx
import pytest

from markcom.commands import SubprocessRunner
from markcom.web_app import create_api, print_openapi

SERVER = """
import sys
from ipaddress import IPv4Address
from pathlib import Path
from markcom.web_app import create_api, serve_with_page
api = create_api("Example")
@api.get("/api/greeting")
def read_greeting() -> str:
    return "hello"
serve_with_page(api, Path(sys.argv[1]), IPv4Address("127.0.0.1"), int(sys.argv[2]))
"""


@pytest.fixture
def port():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        return free.getsockname()[1]


@pytest.fixture
def site(tmp_path, port, monkeypatch):
    # webbrowser runs this command rather than opening a real browser
    monkeypatch.setenv("BROWSER", "true")
    (tmp_path / "index.html").write_bytes(b"<title>Page</title>")
    runner = SubprocessRunner(frozenset({sys.executable}), os.environ)
    command = [sys.executable, "-c", SERVER, str(tmp_path), str(port)]
    with (
        runner.run_in_background(command, timedelta(seconds=5)),
        # retries cover the moment before the server listens
        httpx.Client(
            base_url=f"http://127.0.0.1:{port}", transport=httpx.HTTPTransport(retries=8)
        ) as client,
    ):
        yield client


def test_serves_the_page_and_the_api_together(site):
    assert "Page" in site.get("/").text
    assert site.get("/api/greeting").json() == "hello"


@pytest.mark.parametrize("header", ["Host", "Origin"])
def test_refuses_other_websites(site, header):
    assert site.get("/api/greeting", headers={header: "http://evil.example"}).status_code == 403


def test_prints_an_api_named_after_its_functions(capsys):
    api = create_api("Example")

    @api.get("/greeting")
    def read_greeting() -> str:
        return "hello"

    print_openapi(api)
    printed = json.loads(capsys.readouterr().out)
    assert printed["paths"]["/greeting"]["get"]["operationId"] == "read_greeting"
