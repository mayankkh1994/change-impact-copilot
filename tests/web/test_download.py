"""The download has the bytes of the `assess` command (R8)."""

import pytest
from conftest import SAMPLE_DATA
from sample_answers import SAMPLE_ANSWERS, FakeClient

from web.conftest import WIRE

REQUESTS = SAMPLE_DATA / "change-requests"


@pytest.fixture
def assess(run, tmp_path, monkeypatch):
    def assess_with(web, *options):
        saved = tmp_path / "saved.md"
        result = run("assess", *options, "--db", web.database, "--output", saved)
        assert result.code == 0, result.err
        return saved.read_bytes()

    return assess_with


def test_ac8_1_part_numbers(ready, check_wire, assess):
    web = ready()
    page = check_wire(web)
    download = web.browser.client.get(page.link("Download the draft"))
    assert download.headers["content-type"] == "text/markdown; charset=utf-8"
    assert download.headers["content-disposition"] == (
        'attachment; filename="draft-assessment-import-1.md"'
    )
    options = ("--replace", WIRE["part-1"], WIRE["replacement-1"], "--in", WIRE["assembly-1"])
    assert download.content == assess(web, *options)


@pytest.mark.parametrize("name", ["ECR-001", "ECR-002", "ECR-003"])
def test_ac8_1_and_ac8_2_written_requests(ready, assess, monkeypatch, name):
    web = ready(SAMPLE_ANSWERS[name])
    path = REQUESTS / f"{name}.md"
    files = {"file": (f"C:\\my files\\{path.name}", path.read_bytes())}
    sending = web.browser.submit(web.browser.get("/"), "Show what will be sent", files=files)
    page = web.browser.submit(sending, "Send")
    download = web.browser.client.get(page.link("Download the draft"))
    prefix = "incomplete-" if name == "ECR-002" else ""
    assert download.headers["content-disposition"] == (
        f'attachment; filename="{prefix}draft-assessment-import-1.md"'
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    monkeypatch.setattr(
        "change_impact.anthropic_client.AnthropicClient",
        lambda _: FakeClient(SAMPLE_ANSWERS[name]),
    )
    assert download.content == assess(web, "--request", path, "--yes")
