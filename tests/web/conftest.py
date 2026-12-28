"""Fixtures for the web page. No test here sends anything: the AI is always a fake."""

import re
import threading
from types import SimpleNamespace

import pytest
from conftest import SAMPLE_DATA
from sample_answers import FakeClient

from change_impact.api_key import ApiKeyError
from change_impact.importer import import_files
from change_impact.web.app import create_app
from web.browser import PORT, Browser

NO_KEY = "There is no API key. Set ANTHROPIC_API_KEY as in .env.example."
SAMPLE_FILES = {
    name: (f"{name}.csv", (SAMPLE_DATA / f"{name}.csv").read_bytes())
    for name in ("parts", "bom", "documents")
}
WIRE = {
    "kind-1": "replace",
    "part-1": "WB-4201",
    "replacement-1": "WB-4202",
    "assembly-1": "AS-1100",
}


class HeldClient(FakeClient):
    """Answers only after `release` is set."""

    def __init__(self, *answers):
        super().__init__(*answers)
        self.called = threading.Event()
        self.release = threading.Event()

    def _next(self):
        self.called.set()
        assert self.release.wait(20)
        return super()._next()


@pytest.fixture
def start_app(tmp_path):
    """Make an app with its own database, and return it with a browser and what it was given."""
    started = []

    def start(*answers, client=None, key="fake-key", database=None, banner=None):
        web = SimpleNamespace(
            client=client or FakeClient(*answers), key=key, database=database or tmp_path / "x.db"
        )

        def find_key():
            if web.key is None:
                raise ApiKeyError(NO_KEY)
            return web.key

        web.app, web.workspace = create_app(
            str(web.database), PORT, find_key, lambda _: web.client, banner
        )
        started.append(web)
        web.browser = Browser(web.app)
        web.sent = lambda: [*web.client.texts, *web.client.facts]
        return web

    yield start
    for web in started:
        if isinstance(web.client, HeldClient):
            web.client.release.set()
        web.workspace.close()


@pytest.fixture
def import_sample(tmp_path):
    """Import the sample data directly, and a changed version of it for a newer import."""

    def run(web, version=1):
        folder = tmp_path / f"version-{version}"
        folder.mkdir()
        paths = []
        for name, (file_name, content) in SAMPLE_FILES.items():
            if name == "parts" and version > 1:
                content += f"NEW-{version},A,New part,component,,released\n".encode()
            paths.append(folder / file_name)
            paths[-1].write_bytes(content)
        result = import_files(*paths, web.database)
        assert result.number == version
        return result

    return run


@pytest.fixture
def replace_database():
    """Delete the database while the server runs, and import other data. It is import 1 again."""

    def run(web):
        web.database.unlink()
        name, content = SAMPLE_FILES["parts"]
        files = SAMPLE_FILES | {"parts": (name, content + b"NEW-1,A,New,component,,released\n")}
        page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
        assert page.heading == "Import 1 was saved"

    return run


@pytest.fixture
def ready(start_app, import_sample):
    """Return an app with the sample data imported."""

    def start(*answers, **options):
        web = start_app(*answers, **options)
        import_sample(web)
        return web

    return start


@pytest.fixture
def check_wire():
    """Check the change of ECR-001 by part numbers, and return the result page."""

    def run(web, changes=WIRE):
        page = web.browser.submit(web.browser.get("/"), "Find what is affected", changes)
        page = wait_for_outcome(web, page)
        assert page.heading == "Draft impact assessment", page.text
        return page

    return run


@pytest.fixture
def prepare():
    """Paste a request, and return the page before sending."""

    def run(web, text):
        page = web.browser.submit(web.browser.get("/"), "Show what will be sent", {"text": text})
        assert page.heading == "Check what will be sent", page.text
        return page

    return run


@pytest.fixture(autouse=True)
def long_wait(monkeypatch):
    """Wait for every job, also on a slow computer. Without this, one could get a working page."""
    monkeypatch.setattr("change_impact.web.app.WAIT_SECONDS", 60)


@pytest.fixture
def short_wait(monkeypatch, long_wait):
    """Show the working page soon, for tests with a job that is held."""
    monkeypatch.setattr("change_impact.web.app.WAIT_SECONDS", 0.05)


@pytest.fixture
def held_checks(monkeypatch):
    """Stop every check until `release` is set."""
    import change_impact.web.workspace as workspace

    hold = SimpleNamespace(started=threading.Event(), release=threading.Event(), changes=[])
    find_impact = workspace.find_impact

    def wait(data, changes):
        hold.changes.append(changes)
        hold.started.set()
        assert hold.release.wait(20)
        return find_impact(data, changes)

    monkeypatch.setattr(workspace, "find_impact", wait)
    yield hold
    hold.release.set()


def wait_for_outcome(web, page):
    """Follow a working page to its outcome, as the browser does. Any other page is the outcome."""
    if not page.path.startswith("/jobs/"):
        return page
    job = web.workspace.find_job(re.fullmatch(r"/jobs/([\w-]+)", page.path)[1])
    pause = threading.Event()
    for _ in range(1000):
        if job.outcome is not None:
            return web.browser.get(page.path)
        pause.wait(0.02)
    raise AssertionError("the job did not end")
