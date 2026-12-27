"""The size of a request is limited while it arrives, and wrong forms are refused (R12)."""

import tempfile

import pytest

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
    """Count what reaches the temporary files of the form parser."""
    sizes = []

    class Counted(tempfile.SpooledTemporaryFile):
        def write(self, data):
            sizes.append(len(data))
            return super().write(data)

    monkeypatch.setattr("starlette.formparsers.SpooledTemporaryFile", Counted)
    return sizes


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
    assert sum(written) <= 151 * MEGABYTE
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


def test_ac12_1_the_largest_import_is_accepted(start_app, written):
    web = start_app()
    files = {name: (f"{name}.csv", b"a" * 50 * MEGABYTE) for name in SAMPLE_FILES}
    page = web.browser.submit(web.browser.get("/"), "Import the three files", files=files)
    assert page.status in (200, 422)  # still running, or refused because of its content
    assert sum(written) == 150 * MEGABYTE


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
