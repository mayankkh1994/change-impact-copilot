"""Reads the file with a change request, after checking its size and content."""

import os

from change_impact.problems import escape_text
from change_impact.validation import PathLike

MAX_REQUEST_BYTES = 20_000


class RequestFileError(Exception):
    """The file cannot be used. The message is safe to display."""


def read_request_file(path: PathLike) -> str:
    """Return the text of the file, or raise RequestFileError."""

    def fail(reason: str) -> RequestFileError:
        return RequestFileError(f"The change request {escape_text(str(path))} {reason}.")

    if os.path.isdir(path):
        raise fail("is a folder, not a file")
    if not os.path.isfile(path):
        raise fail("was not found")
    too_large = (
        f"is larger than the limit of {MAX_REQUEST_BYTES:,} bytes; "
        "shorten it, or split it into several requests"
    )
    try:
        with open(path, "rb") as file:
            if os.fstat(file.fileno()).st_size > MAX_REQUEST_BYTES:
                raise fail(too_large)
            content = file.read(MAX_REQUEST_BYTES + 1)
    except OSError as error:
        raise fail(f"could not be opened ({type(error).__name__})") from error
    if len(content) > MAX_REQUEST_BYTES:  # it grew after the size check
        raise fail(too_large)

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = None
    if text is None or "\0" in text:
        raise fail("is not a UTF-8 text file; save it as plain text in UTF-8")
    if not text.strip():
        raise fail("is empty")
    return text
