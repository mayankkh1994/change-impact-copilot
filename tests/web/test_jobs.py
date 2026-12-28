"""Work in the background, several tabs, and reloading (R10, AC13.2)."""

import re
import threading

import pytest
from sample_answers import ECR_001, request_text

from change_impact.web.jobs import Job, JobQueue, new_reference
from web.conftest import WIRE, HeldClient, wait_for_outcome


def test_references_cannot_be_guessed():
    references = {new_reference() for _ in range(1000)}
    assert len(references) == 1000
    assert all(re.fullmatch(r"[\w-]{32}", reference) for reference in references)  # 192 bits


def test_ac10_1_working_page_and_outcome(ready, held_checks, short_wait):
    web = ready()
    page = web.browser.submit(web.browser.get("/"), "Find what is affected", WIRE)
    assert page.path.startswith("/jobs/")
    assert page.heading == "Check of part numbers"
    assert re.search(r"Running since \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC", page.text)
    assert "minutes" not in page.text  # only for AI calls
    refresh = page.root.one("meta", **{"http-equiv": "refresh"})
    assert refresh.attributes["content"] == "3"  # the page loads itself again, nothing else
    assert page.link("Check now") == page.path

    held_checks.release.set()
    result = wait_for_outcome(web, page)
    assert result.path.startswith("/results/")
    assert result.heading == "Draft impact assessment"


def test_ac10_1_a_quick_job_needs_no_working_page(ready, check_wire):
    assert check_wire(ready()).response.history[0].headers["location"].startswith("/results/")


def test_ac10_1_an_ai_call_can_take_minutes(ready, prepare, short_wait):
    web = ready(client=HeldClient(ECR_001))
    page = web.browser.submit(prepare(web, request_text("ECR-001")), "Send")
    assert page.heading == "Reading of a written request by AI"
    assert "several minutes" in page.text
    web.client.release.set()
    assert wait_for_outcome(web, page).heading == "Draft impact assessment"


def test_ac10_2_the_start_page_lists_the_work(ready, check_wire, prepare, short_wait):
    web = ready(client=HeldClient(ECR_001))
    first = check_wire(web)
    second = check_wire(web)
    running = web.browser.submit(prepare(web, request_text("ECR-001")), "Send")
    page = web.browser.get("/")
    link = next(link for link in page.main.all("a") if "Reading" in link.text)
    assert link.attributes["href"] == running.path
    assert re.search(
        r"Reading of a written request by AI Running since [\d-]+ [\d:]+ UTC, with import 1",
        page.text,
    )
    results = [
        link.attributes["href"] for link in page.main.all("a") if "Draft assessment" in link.text
    ]
    assert results == [second.path, first.path]
    assert re.search(
        r"Draft assessment of part numbers [\d-]+ [\d:]+ UTC, with import 1", page.text
    )

    web.client.release.set()  # nobody looks at the working page any more
    wait_for_outcome(web, running)
    page = web.browser.get("/")
    assert "Running or waiting" not in page.text
    assert "Draft assessment of a written request" in page.text


def test_ac10_3_order_and_limit(ready, held_checks, short_wait):
    web = ready()
    pages = [
        web.browser.submit(web.browser.get("/"), "Find what is affected", {**WIRE, **more})
        for more in (
            {},
            {"assembly-1": ""},
            {"kind-1": "revise", "replacement-1": "", "assembly-1": ""},
            {"kind-1": "remove", "replacement-1": ""},
            {},
            {},
        )
    ]
    assert all(page.path.startswith("/jobs/") for page in pages)
    assert "Waiting since" in pages[1].text
    form = {**WIRE, "part-7": "PK-6001", "kind-7": "revise"}
    refused = web.browser.submit(web.browser.get("/"), "Find what is affected", form)
    assert refused.status == 503
    assert "Nothing was started, because 5 other jobs are already waiting" in refused.text
    for name, value in form.items():
        if not name.startswith("kind"):
            assert refused.root.one("input", id=name).attributes["value"] == value

    held_checks.release.set()
    results = [wait_for_outcome(web, page) for page in pages]
    assert "replace WB-4201 with WB-4202 in AS-1100" in results[0].text
    assert "replace WB-4201 with WB-4202 everywhere" in results[1].text
    assert "revise WB-4201 everywhere" in results[2].text
    assert "remove WB-4201 from AS-1100" in results[3].text
    assert len({page.path for page in results}) == 6
    kinds = [changes[0].kind for changes in held_checks.changes]
    assert kinds == ["replace", "replace", "revise", "remove", "replace", "replace"]
    again = wait_for_outcome(web, web.browser.submit(refused, "Find what is affected"))
    assert again.heading == "Draft impact assessment"  # there is room again


def test_ac10_6_reloading_does_nothing_again(ready, prepare, held_checks):
    held_checks.release.set()
    web = ready(ECR_001)
    start = web.browser.get("/")
    result = web.browser.submit(start, "Find what is affected", WIRE)
    sending = prepare(web, request_text("ECR-001"))
    reading = web.browser.submit(sending, "Send")
    for page in (start, result, sending, reading, result.response.history[0], sending):
        path = page.url.raw_path.decode() if hasattr(page, "url") else page.path
        if path != "/changes":
            web.browser.get(path)
    assert len(held_checks.changes) == 1 and len(web.sent()) == 1
    assert len(web.workspace.list_results()) == 2


def test_ac13_2_a_failed_job_does_not_stop_the_others(ready, monkeypatch, check_wire):
    web = ready()

    def fail(*_):
        raise MemoryError("secret detail")

    with monkeypatch.context() as patch:
        patch.setattr("change_impact.web.workspace.find_impact", fail)
        page = web.browser.submit(web.browser.get("/"), "Find what is affected", WIRE)
    assert page.status == 500
    assert "unexpected problem (MemoryError). Nothing was sent." in page.text
    assert "secret" not in page.html
    assert page.link("Go to the start page") == "/"
    check_wire(web)


def test_ac13_2_a_failed_import(ready, monkeypatch):
    web = ready()

    def fail(*_, **__):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("change_impact.web.workspace.import_files", fail)
    files = dict.fromkeys(("parts", "bom", "documents"), ("a.csv", b"x"))
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
    assert page.status == 500
    assert "saved completely or not at all" in page.text
    assert not list(web.workspace.upload_folder.iterdir())
    assert "Product data in use: import 1" in web.browser.get("/").text


def test_old_jobs_are_forgotten_but_never_running_ones(ready, held_checks, short_wait, monkeypatch):
    monkeypatch.setattr("change_impact.web.workspace.MAX_REMEMBERED", 1)
    web = ready()
    pages = [
        web.browser.submit(web.browser.get("/"), "Find what is affected", WIRE) for _ in range(3)
    ]
    assert len(web.workspace.list_running_jobs()) == 3
    held_checks.release.set()
    wait_for_outcome(web, pages[2])
    web.browser.submit(web.browser.get("/"), "Find what is affected", WIRE)
    expired = web.browser.get(pages[0].path)
    assert expired.status == 404 and "This page has expired" in expired.text


@pytest.mark.parametrize("waiting", [0, 2])
def test_the_queue_counts_one_running_job(waiting):
    release = threading.Event()
    done = threading.Event()
    queue = JobQueue("test", waiting, lambda job, error: error)

    def work(job):
        release.wait(20)
        return job.kind

    jobs = [Job("check") for _ in range(waiting + 2)]
    assert [queue.submit(job, work) for job in jobs] == [True] * (waiting + 1) + [False]
    assert queue.is_busy
    release.set()
    while not all(job.outcome for job in jobs[:-1]):
        done.wait(0.01)
    assert not queue.is_busy and queue.submit(jobs[-1], work)
