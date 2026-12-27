"""Reads the file with a change request, after checking its size and content."""

import os

from change_impact.problems import escape_text
from change_impact.validation import PathLike

MAX_REQUEST_BYTES = 20_000


class RequestFileError(Exception):
    """The file cannot be used. The message is safe to display."""


def read_request_file(path: PathLike) -> str:
    """Return the text of the file, or raise RequestFileError."""
    subject = f"The change request {escape_text(str(path))}"
    if os.path.isdir(path):
        raise RequestFileError(f"{subject} is a folder, not a file.")
    if not os.path.isfile(path):
        raise RequestFileError(f"{subject} was not found.")
    try:
        with open(path, "rb") as file:
            content = file.read(MAX_REQUEST_BYTES + 1)  # enough to see that it is too large
    except OSError as error:
        raise RequestFileError(
            f"{subject} could not be opened ({type(error).__name__})."
        ) from error
    return check_request(content, subject)


def check_request(content: bytes, subject: str, pasted: bool = False) -> str:
    """Return the text of a change request, or raise RequestFileError.

    `subject` starts the message, and must be safe to display. The text is from a file, unless it
    was pasted.
    """
    if len(content) > MAX_REQUEST_BYTES:
        raise RequestFileError(
            f"{subject} is larger than the limit of {MAX_REQUEST_BYTES:,} bytes; "
            "shorten it, or split it into several requests."
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = None
    if pasted and text is not None and "\0" in text:
        raise RequestFileError(
            f"{subject} has a NUL character, which is not text. Copy the text again from the "
            "document, or type the part around it yourself."
        )
    if text is None or "\0" in text:
        raise RequestFileError(
            f"{subject} is not a UTF-8 text file; save it as plain text in UTF-8."
        )
    if not text.strip():
        raise RequestFileError(f"{subject} is empty.")
    return text
