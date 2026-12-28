"""Opens every kind of page once, with a chosen text in every place that can hold one."""

import csv
import io

import pytest
from conftest import BOM_HEADER, DOCUMENTS_HEADER, PARTS_HEADER, csv_text, link
from sample_answers import NOT_STATED, FakeClient, answer, change, named, said, unclear

from web.browser import Page
from web.conftest import HeldClient, wait_for_outcome

SEND = "Show what will be sent"
FIND = "Find what is affected"
IMPORT = "Import the three files"


def _csv(header, rows):
    target = io.StringIO()
    csv.writer(target).writerows([header.split(","), *rows])
    return target.getvalue().encode()


def open_all(start_app, tmp_path, text, name, banner=None):
    """Return each page by its name. `text` is in the data and requests, `name` in file names."""
    pages = {}
    folder = tmp_path / f"all-{len(list(tmp_path.iterdir()))}"
    folder.mkdir()
    request = f"Revise LOW.\nThe reason is {text}\nAlso {text}\nSee MID.\u200b"
    reading = answer(
        change("revise", "Revise LOW", named("LOW")),
        reason=said(f"The reason is {text}"),
        other=[f"Also {text}"],
    )
    vague = answer(change("replace", f"Also {text}", NOT_STATED, unclear(text)))
    unusable = answer(change("revise", f"Not there: {text}", named("LOW")))
    web = start_app(
        client=FakeClient(reading, vague, unusable),
        database=folder / "x.db",
        banner=banner,
    )
    browser = web.browser
    files = {
        "parts": _csv(
            PARTS_HEADER,
            [
                ["TOP", "A", text, "finished_good", "", "released"],
                ["MID", "A", text, "assembly", "", "released"],
                ["LOW", "A", text, "die", "", "in_review"],
                ["NEW", "A", text, "die", "", "in_review"],
            ],
        ),
        "bom": csv_text(BOM_HEADER, [link("TOP", "MID"), link("MID", "LOW")]).encode(),
        "documents": _csv(
            DOCUMENTS_HEADER,
            [["DOC-1", text, "drawing", "A", "TOP"], ["DOC-2", text, "drawing", "A", "LOW"]],
        ),
    }
    files = {kind: (name, content) for kind, content in files.items()}

    first = pages["start without an import"] = browser.get("/")
    broken = files | {"parts": (name, files["parts"][1].replace(b"assembly", b"<b>&amp;"))}
    pages["import with errors"] = browser.submit(first, IMPORT, files=broken)
    pages["import errors in the form"] = browser.submit(first, IMPORT)
    pages["import"] = browser.submit(first, IMPORT, files=files)
    start = pages["start"] = browser.get("/")
    pages["already imported"] = browser.submit(start, IMPORT, files=files)

    wrong = {"kind-1": "revise", "part-1": text, "kind-5": "remove", "part-5": "LOW"}
    pages["errors in the changes"] = browser.submit(start, FIND, wrong)
    pages["incomplete change"] = browser.submit(start, FIND, {"replacement-4": text})
    changes = {"kind-1": "replace", "part-1": "LOW", "replacement-1": "NEW"}
    result = pages["result"] = browser.submit(start, FIND, changes)
    assert result.heading == "Draft impact assessment", result.text
    pages["edit"] = browser.get(result.link("Edit these changes"))
    pages["found"] = browser.submit(result, "Find", {"number": "LOW"})
    pages["not found"] = browser.submit(result, "Find", {"number": text})
    pages["parts"] = browser.get(f"{result.path}/parts")
    pages["documents"] = browser.get(f"{result.path}/documents")
    pages["parts of a document"] = browser.get(f"{result.path}/documents/1")
    pages["facts"] = browser.submit(result, "Add a paragraph worded by AI")

    pages["request errors"] = browser.submit(start, SEND, {"text": text}, {"file": (name, b"x")})
    pages["unreadable request"] = browser.submit(start, SEND, files={"file": (name, b"\xff")})
    sending = browser.submit(start, SEND, files={"file": (name, request.encode())})
    pages["before sending"] = sending
    pages["reading"] = browser.submit(sending, "Send")
    assert pages["reading"].heading == "Draft impact assessment", pages["reading"].text
    pages["already sent"] = browser.get(sending.path)
    sending = browser.submit(start, SEND, {"text": request})
    pages["incomplete"] = browser.submit(sending, "Send")
    assert "(incomplete)" in pages["incomplete"].heading
    sending = browser.submit(start, SEND, {"text": request})
    pages["failed reading"] = browser.submit(sending, "Send")
    pages["start with results"] = browser.get("/")

    web.key = None
    pages["start without a key"] = browser.get("/")
    pages["result without a key"] = browser.get(result.path)
    web.key = "fake-key"
    held = HeldClient(reading)
    web.client = held
    sending = browser.submit(start, SEND, {"text": request})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("change_impact.web.app.WAIT_SECONDS", 0.05)
        working = pages["working"] = browser.submit(sending, "Send")
    assert working.path.startswith("/jobs/"), working.path
    held.release.set()
    wait_for_outcome(web, working)

    pages["unknown address"] = browser.get("/unknown")
    pages["wrong method"] = browser.get("/import")
    pages["expired result"] = browser.get("/results/x")
    pages["damaged form"] = browser.post("/changes", {"text": text})
    pages["too large"] = browser.post("/changes", {"text": "x" * 200_000})
    pages["wrong host"] = Page(browser.client.get("/", headers={"Host": "evil.example"}))
    web.database.write_bytes(b"something else")
    pages["unusable database"] = browser.get("/")
    pages["result without a database"] = browser.get(result.path)
    return pages
