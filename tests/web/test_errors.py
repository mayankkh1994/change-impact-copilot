"""Every failure has a clear page, and the log has no data (R13, AC1.5)."""

import logging
import re
import sqlite3
import threading
from contextlib import closing

import pytest
from sample_answers import ECR_001, FakeClient, request_text

from change_impact.web.forms import row_field_names
from web.conftest import WIRE

SECRET = "secret detail C:\\code\\app.py"  # noqa: S105 - the text of an exception


def assert_error_page(page, status):
    assert page.status == status
    assert page.heading == "This did not work"
    assert page.link("Go to the start page") == "/"
    for hidden in ("Traceback", "secret", ".py", "fake-key"):
        assert hidden not in page.html


def test_ac1_5_start_page_without_an_import(start_app):
    page = start_app().browser.get("/")
    assert "There is no import yet" in page.text
    assert [button.text for button in page.root.all("button")] == ["Import the three files"]


def test_ac1_5_start_page_with_an_import(ready):
    page = ready().browser.get("/")
    assert "Product data in use: import 1" in page.text
    assert re.search(r"imported on \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC", page.text)
    assert "15 parts, 16 BOM links and 11 documents" in page.text
    assert "From parts.csv, bom.csv and documents.csv" in page.text
    assert page.has_button("Find what is affected") and page.has_button("Show what will be sent")


def test_ac13_1_unknown_and_wrong_addresses(ready, check_wire):
    web = ready()
    result = check_wire(web).path
    for address in (
        "/unknown",
        "/import/",
        f"{result}/unknown",
        f"{result}/parts?page=2",
        f"{result}/parts?page=0",
        f"{result}/parts?page=-1",
        f"{result}/parts?page=x",
        f"{result}/parts?page=99999999999999999999999",
        f"{result}/documents/0",
        f"{result}/documents/9",
        f"{result}/documents/x",
        f"{result}/documents/1?page=2",
    ):
        page = web.browser.get(address)
        assert_error_page(page, 404)
        assert "no page at this address" in page.text
    assert_error_page(web.browser.get("/import"), 405)
    assert_error_page(web.browser.post("/"), 405)


@pytest.mark.parametrize("address", ["/jobs/x", "/results/x", "/send/x", "/results/x/download"])
def test_ac13_1_unknown_references(ready, address):
    page = ready().browser.get(address)
    assert_error_page(page, 404)
    assert "start page" in page.text


def test_ac13_1_unexpected_failure_of_a_page(ready, monkeypatch, caplog):
    web = ready()

    def fail(*_):
        raise RuntimeError(SECRET)

    with monkeypatch.context() as patch:
        patch.setattr(web.workspace, "list_results", fail)
        page = web.browser.get("/")
    assert_error_page(page, 500)
    assert "secret" not in caplog.text and "RuntimeError" in caplog.text
    assert web.browser.get("/").status == 200


def test_ac13_3_the_database_becomes_unusable(ready, check_wire):
    web = ready()
    result = check_wire(web)
    content = web.database.read_bytes()
    web.database.write_bytes(b"something else")
    message = "is not a Change Impact Copilot database."
    start = web.browser.get("/")
    assert_error_page(start, 503)
    assert message in start.text
    changes = web.browser.post(
        "/changes",
        {
            f"{name}-{number}": WIRE.get(f"{name}-{number}", "")
            for number in range(1, 21)
            for name in ("kind", "part", "replacement", "assembly")
        },
    )
    assert_error_page(changes, 503)
    shown = web.browser.get(result.path)
    assert shown.status == 200 and message in shown.text  # a result does not need the database
    web.database.write_bytes(content)
    assert web.browser.get("/").status == 200


def test_ac13_3_a_locked_database_is_waited_for(ready):
    """The `import` command locks it for some seconds when it saves a large import."""
    web = ready()
    pages = {}

    def ask(name, action):
        pages[name] = action()

    rows = dict.fromkeys(row_field_names(), "") | WIRE
    threads = [
        threading.Thread(target=ask, args=("start", lambda: web.browser.get("/"))),
        threading.Thread(target=ask, args=("check", lambda: web.browser.post("/changes", rows))),
    ]
    with closing(sqlite3.connect(web.database, isolation_level=None)) as other:
        other.execute("BEGIN EXCLUSIVE")
        for thread in threads:
            thread.start()
        threads[0].join(3)
        assert not pages
    for thread in threads:
        thread.join()
    assert "Product data in use: import 1" in pages["start"].text
    assert pages["check"].heading == "Draft impact assessment"


def test_ac13_3_a_database_that_stays_locked(ready, monkeypatch):
    monkeypatch.setattr("change_impact.web.workspace.PAGE_LOCK_SECONDS", 0.2)
    web = ready()
    with closing(sqlite3.connect(web.database, isolation_level=None)) as other:
        other.execute("BEGIN EXCLUSIVE")
        page = web.browser.get("/")
    assert_error_page(page, 503)
    assert "database is locked" in page.text


def test_ac13_4_the_log_has_no_data(ready, check_wire, prepare, caplog):
    caplog.set_level(logging.INFO)
    web = ready(ECR_001, RuntimeError(SECRET))
    result = check_wire(web)
    web.browser.submit(result, "Find", {"number": "FG-1002"})
    web.browser.get(f"{result.path}/parts?page=1")
    page = web.browser.submit(prepare(web, request_text("ECR-001")), "Send")
    failed = web.browser.submit(prepare(web, request_text("ECR-001")), "Send")
    assert_error_page(failed, 500)
    web.browser.submit(
        web.browser.get("/"),
        "Import the three files",
        files={name: ("secret-name.csv", b"secret,x\n") for name in ("parts", "bom", "documents")},
    )
    web.browser.get("/secret-address?secret=1")
    web.browser.post("/changes", {"secret": "secret"})

    own = [record.getMessage() for record in caplog.records if "change_impact" in record.name]
    log = "\n".join(own)
    assert re.search(r"^start page: 200 in \d+ ms$", log, re.MULTILINE)
    assert re.search(r"^check: 303 in \d+ ms$", log, re.MULTILINE)
    assert re.search(r"^unknown address: 404 in \d+ ms$", log, re.MULTILINE)
    assert "Job reading: Failed" in log and "RuntimeError" in log
    assert "req_fake" in log  # the ID of the AI request
    for hidden in ("secret", "FG-", "WB-", "AS-1100", "fake-key", "?", "/", ".csv"):
        assert hidden not in log, hidden
    for reference in (page.path.split("/")[2], result.path.split("/")[2]):
        assert reference not in log


def test_ac13_4_only_our_own_messages_are_shown_in_full():
    from change_impact.web.server import _SafeFormatter

    formatter = _SafeFormatter()

    def show(name, message, error=None):
        information = None if error is None else (type(error), error, None)
        record = logging.LogRecord(name, logging.ERROR, "x.py", 1, message, (), information)
        return formatter.format(record)

    assert show("change_impact.web.jobs", "3 jobs").endswith("ERROR 3 jobs")
    other = show("uvicorn.error", SECRET, ValueError(SECRET))
    assert other.endswith("ERROR message from uvicorn.error: ValueError")


def test_ac13_2_a_client_that_cannot_be_made(ready, prepare):
    class Broken(FakeClient):
        def read(self, text):
            raise RuntimeError(SECRET)

    web = ready(client=Broken())
    page = web.browser.submit(prepare(web, request_text("ECR-001")), "Send")
    assert_error_page(page, 500)
    assert "may already have been sent to Anthropic" in page.text
    assert page.has_button("Prepare the same text again")
