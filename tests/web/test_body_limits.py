"""The size of a request is limited while it arrives, and wrong forms are refused (R12)."""

import errno
import io
from collections import Counter
from pathlib import Path

import pytest
from sample_answers import ECR_001
from starlette.datastructures import UploadFile

from change_impact.importer import import_files
from change_impact.model_client import ModelError
from change_impact.web.forms import row_field_names
from change_impact.web.request_checks import MAX_FORM_BYTES, MEGABYTE
from web.browser import ORIGIN, Page, encode_multipart, send_in_pieces
from web.conftest import SAMPLE_FILES, WIRE

EMPTY_ROWS = dict.fromkeys(row_field_names(), "")


def send(web, address, content, content_type="application/x-www-form-urlencoded", **headers):
    headers |= {"Origin": ORIGIN, "Content-Type": content_type}
    return Page(web.browser.client.post(address, content=content, headers=headers))


def assert_refused(web, page, status):
    assert page.status == status, page.text
    assert page.heading == "This did not work"
    assert not web.workspace.list_running_jobs() and not web.workspace.list_results()
    assert not list(web.workspace.upload_folder.iterdir())
    assert web.workspace.current_import().number == 1


@pytest.fixture
def written(monkeypatch):
    """Count the bytes that go into each file while the form arrives, by the path of the file."""
    sizes = Counter()
    write = UploadFile.write

    async def count(self, data):
        sizes[self.file.name] += len(data)
        await write(self, data)

    monkeypatch.setattr(UploadFile, "write", count)
    return sizes


@pytest.fixture
def imported(monkeypatch):
    """Return the paths that the import gets, with their sizes at that moment."""
    seen = {}

    def look(*arguments, **options):
        seen.update({str(path): path.stat().st_size for path in arguments[:3]})
        return import_files(*arguments, **options)

    monkeypatch.setattr("change_impact.web.workspace.import_files", look)
    return seen


@pytest.mark.parametrize("chunked", [False, True])
def test_ac12_1_an_import_that_is_too_large(ready, written, chunked):
    web = ready()
    boundary = "multipart/form-data; boundary=x"
    head = b'--x\r\nContent-Disposition: form-data; name="parts"; filename="a.csv"\r\n\r\n'

    def pieces():
        yield head
        for _ in range(152):
            yield bytes(MEGABYTE)

    if chunked:
        page = send_in_pieces(web.app, "/import", pieces(), {"Content-Type": boundary})
    else:
        page = send(web, "/import", b"".join(pieces()), boundary)
    assert_refused(web, page, 413)
    assert "151 MB in total" in page.text
    assert sum(written.values()) <= 151 * MEGABYTE
    assert bool(written) == chunked  # a truthful length is enough to refuse it at once


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("address", ["/changes", "/requests", "/results/x/find", "/send/x"])
def test_ac12_1_another_form_that_is_too_large(ready, address, chunked):
    web = ready()
    content = b"text=" + b"a" * MAX_FORM_BYTES
    if chunked:
        pieces = [content[start : start + 1000] for start in range(0, len(content), 1000)]
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        page = send_in_pieces(web.app, address, pieces, headers)
    else:
        page = send(web, address, content)
    assert_refused(web, page, 413)
    assert "100 KB" in page.text


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("kind", ["text/plain", "application/x-www-form-urlencoded", None])
def test_ac12_1_a_form_without_fields_has_no_effect(ready, check_wire, prepare, kind, chunked):
    web = ready(ModelError("timeout", "No answer."), ECR_001)
    failed = web.browser.submit(prepare(web, "Replace A"), "Send")
    result = check_wire(web)
    page = prepare(web, "Replace B")
    before = len(web.workspace._preparations)
    sent = web.sent()
    for address in (
        page.form("Send").attributes["action"],
        page.form("Do not send").attributes["action"],
        failed.form("Prepare the same text again").attributes["action"],
        f"{result.path}/paragraph",
    ):
        headers = {} if kind is None else {"Content-Type": kind}
        if chunked:
            refused = send_in_pieces(web.app, address, [bytes(1000)] * 200, headers)
        else:
            headers["Origin"] = ORIGIN
            content = bytes(200_000)
            refused = Page(web.browser.client.post(address, content=content, headers=headers))
        assert refused.status == 413 and "100 KB" in refused.text, address
    assert web.sent() == sent and len(web.workspace._preparations) == before
    assert web.browser.get(page.path).has_button("Send")
    assert web.browser.submit(page, "Send").status == 502  # an unusable answer, so it was sent
    assert len(web.sent()) == len(sent) + 1


def test_ac12_1_an_import_that_is_not_form_data(ready):
    web = ready()
    pieces = (bytes(MEGABYTE) for _ in range(152))
    page = send_in_pieces(web.app, "/import", pieces, {"Content-Type": "text/plain"})
    assert_refused(web, page, 413)


def test_ac12_1_the_largest_import_is_accepted(start_app, written, imported):
    web = start_app()
    files = {name: (f"{name}.csv", b"a" * 50 * MEGABYTE) for name in SAMPLE_FILES}
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
    assert page.status == 422  # refused because of its content
    assert sum(written.values()) == 150 * MEGABYTE
    # The import reads the very files that the form was written to, so there is no second copy.
    assert imported == written


def test_ac12_1_a_file_above_its_own_limit_is_not_copied(ready, written, imported):
    web = ready()
    files = SAMPLE_FILES | {"bom": ("large.csv", b"a" * 140 * MEGABYTE)}
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
    assert "BOM file large.csv The file is larger than the limit of 50 MB" in page.text
    assert imported == written and max(written.values()) == 140 * MEGABYTE
    assert not list(web.workspace.upload_folder.iterdir())


@pytest.mark.parametrize("failing", ["write", "close"])
def test_ac12_4_a_full_disk(ready, monkeypatch, failing):
    """Python keeps the end of a file in memory, so a full disk can be found only at the end."""
    web = ready()
    full = OSError(errno.ENOSPC, "No space left on device")
    opened = []

    class FullDisk(io.FileIO):
        def write(self, data):
            raise full

    class FailsToClose(io.BufferedRandom):
        def close(self):
            is_open = not self.closed
            super().close()
            if is_open:
                raise full

    def open_file(path, mode):
        if opened:
            file = original(path, mode)
        elif failing == "write":
            file = io.BufferedRandom(FullDisk(path, "xb+"))
        else:
            file = FailsToClose(io.FileIO(path, "xb+"))
        opened.append(file)
        return file

    original = Path.open
    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", open_file)
        # The first file fails after the last one was opened, or only when all are closed.
        body, content_type = encode_multipart([], list(SAMPLE_FILES.items()))
        page = send(web, "/import", body, content_type)
    assert len(opened) == 3 and all(file.closed for file in opened)
    assert_refused(web, page, 500)


def test_ac12_2_the_limits_of_one_file(ready):
    web = ready()
    files = SAMPLE_FILES | {"bom": ("large.csv", b"a" * (50 * MEGABYTE + 1))}
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
    assert page.heading == "Nothing was imported"
    assert "BOM file large.csv The file is larger than the limit of 50 MB" in page.text

    rows = "DOC-1,T,drawing,A,WB-4201\n" * 100_001
    content = f"document_id,title,type,revision,part_number\n{rows}".encode()
    files = SAMPLE_FILES | {"documents": ("many.csv", content)}
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
    assert "more than the limit of 100,000 data rows" in page.text


def test_ac12_3_wrong_fields_in_a_form(ready):
    web = ready()
    pairs = list((EMPTY_ROWS | WIRE).items())
    for fields in (
        [],
        pairs[1:],
        [*pairs, ("extra", "x")],
        [*pairs[1:], ("extra", "x")],
        [*pairs, pairs[0]],
        [*pairs[1:], pairs[1]],
        list((EMPTY_ROWS | WIRE | {"kind-1": "destroy"}).items()),
        list((EMPTY_ROWS | WIRE | {"part-1": "x" * 1001}).items()),
    ):
        body, content_type = encode_multipart(fields, [])
        assert_refused(web, send(web, "/changes", body, content_type), 400)
    # A file in place of a field
    body, content_type = encode_multipart(pairs[1:], [("kind-1", ("a.txt", b"replace"))])
    assert_refused(web, send(web, "/changes", body, content_type), 400)
    allowed = web.browser.post("/changes", EMPTY_ROWS | WIRE | {"part-1": "x" * 1000})
    assert allowed.status == 422  # it reached the engine, which does not know this part


def test_ac12_3_wrong_files_in_a_form(ready):
    web = ready()
    files = list(SAMPLE_FILES.items())
    for fields, chosen in (
        ([], files[1:]),
        ([], [*files, files[0]]),
        ([], [*files, ("extra", files[0][1])]),
        ([("extra", "x")], files),
        ([("parts", "text")], files[1:]),
    ):
        body, content_type = encode_multipart(fields, chosen)
        assert_refused(web, send(web, "/import", body, content_type), 400)


def test_ac12_3_broken_multipart_data(ready):
    web = ready()
    body, content_type = encode_multipart([], list(SAMPLE_FILES.items()))
    for content, kind in (
        (body, "multipart/form-data"),
        (body, "multipart/form-data; boundary=other"),
        (body, "text/plain"),
        (body, ""),
        (body[: len(body) // 2], content_type),
        (body[:-60], content_type),
        (b"--", content_type),
        (b"", content_type),
        (body.replace(b"name=", b"nome="), content_type),
        (bytes(1000), content_type),
    ):
        assert_refused(web, send(web, "/import", content, kind), 400)


def test_ac12_3_values_for_find(ready, check_wire):
    web = ready()
    result = check_wire(web)
    assert web.browser.post(f"{result.path}/find", {"number": "x" * 1001}).status == 400
    assert web.browser.post(f"{result.path}/find", {"other": "x"}).status == 400
    assert web.browser.post(f"{result.path}/find", {"number": "x" * 1000}).status == 200
