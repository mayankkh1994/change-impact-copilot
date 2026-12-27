"""The checks of the request file (AC6.1, AC8.2)."""

import pytest

from change_impact.request_file import MAX_REQUEST_BYTES, RequestFileError, read_request_file


@pytest.mark.parametrize(
    ("content", "text"),
    [
        (b"\xef\xbb\xbfReplace A\r\nwith B", "Replace A\r\nwith B"),
        ("Größe".encode(), "Größe"),
        (b"a" * MAX_REQUEST_BYTES, "a" * MAX_REQUEST_BYTES),
    ],
)
def test_ac6_1_usable_files(tmp_path, content, text):
    path = tmp_path / "request.txt"
    path.write_bytes(content)
    assert read_request_file(path) == text


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"a" * (MAX_REQUEST_BYTES + 1), "is larger than the limit of 20,000 bytes"),
        (b"\xff" * (MAX_REQUEST_BYTES + 1), "is larger than"),
        (b"caf\xe9", "is not a UTF-8 text file"),
        ("Replace A".encode("utf-16"), "is not a UTF-8 text file"),
        (b"Replace\0A", "is not a UTF-8 text file"),
        (b"", "is empty"),
        (b"\xef\xbb\xbf \r\n\t\n", "is empty"),
    ],
)
def test_ac6_1_wrong_content(tmp_path, content, reason):
    path = tmp_path / "request.txt"
    path.write_bytes(content)
    with pytest.raises(RequestFileError, match=reason) as refused:
        read_request_file(path)
    assert "request.txt" in str(refused.value)


def test_ac6_1_wrong_paths(tmp_path):
    with pytest.raises(RequestFileError, match="is a folder"):
        read_request_file(tmp_path)
    for name in ("missing.md", "a\0b", "x\x1b[1m"):
        with pytest.raises(RequestFileError, match="was not found") as refused:
            read_request_file(tmp_path / name)
        assert str(refused.value).isprintable()


def test_ac6_1_a_file_that_cannot_be_opened(tmp_path, monkeypatch):
    path = tmp_path / "locked.md"
    path.write_text("text")

    def refuse(*_):
        raise PermissionError("detail")

    monkeypatch.setattr("builtins.open", refuse)
    with pytest.raises(RequestFileError, match=r"locked.md could not be opened \(Permission"):
        read_request_file(path)
