"""The demo script with sample answers, in its own process (AC15.2)."""

import re
from pathlib import Path

import pytest
from demo_web import BANNER
from sample_answers import request_text

from web.browser import parse
from web.conftest import SAMPLE_FILES, WIRE
from web.server_process import run_server

SCRIPT = Path(__file__).parent.parent.parent / "scripts" / "demo_web.py"


@pytest.fixture
def demo(tmp_path):
    with run_server(tmp_path, SCRIPT, "--port", "0") as server:
        yield server


def test_ac15_2_the_whole_path_without_a_key(demo, tmp_path):
    def get(address):
        page = parse(demo.request("GET", address).content.decode())
        assert page.one("p", **{"class": "banner"}).text == BANNER, address
        return page

    def send(address, fields=(), files=()):
        """Submit a form, and follow it to its outcome."""
        response = demo.send_form(address, fields, files)
        address = response.getheader("Location")
        assert response.status == 303, response.content
        while demo.request("GET", address).getheader("Location"):
            address = demo.request("GET", address).getheader("Location")
        return address

    def read(text):
        prepared = send("/requests", [("text", text)], [("file", ("", b""))])
        assert "Check what will be sent" in get(prepared).one("h1").text
        return send(prepared)

    assert "There is no import yet" in get("/").text
    assert "Import 1 was saved" in get(send("/import", files=SAMPLE_FILES.items())).text
    rows = {
        f"{name}-{number}": WIRE.get(f"{name}-{number}", "")
        for number in range(1, 21)
        for name in ("kind", "part", "replacement", "assembly")
    }
    results = [send("/changes", rows.items()), read(request_text("ECR-001"))]
    for result in results:
        assert "Affected parts" in get(result).text
        prepared = send(f"{result}/paragraph")
        assert "FG-1001" in get(prepared).one("pre").text
        assert "AI wording: The proposal is to replace" in get(send(prepared)).text
    assert "(incomplete)" in get(read(request_text("ECR-002"))).one("h1").text
    assert "PK-6001" in get(read(request_text("ECR-003"))).text
    unknown = get(read("Another text")).text
    assert "This demo has sample answers only for ECR-001, ECR-002, ECR-003" in unknown
    assert "Nothing was sent." in unknown

    seconds, code, log = demo.stop()
    assert (code, seconds < 5) == (130, True), log
    assert "Traceback" not in log
    assert not list((tmp_path / "temporary").iterdir())
    assert not list(tmp_path.glob("*.db"))


def test_ac15_2_the_package_does_not_contain_the_script():
    package = SCRIPT.parent.parent / "src" / "change_impact"
    settings = (SCRIPT.parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'packages.find\]\nwhere = \["src"\]', settings)
    for path in package.rglob("*.py"):
        assert "sample_answers" not in path.read_text(encoding="utf-8")
