"""Saves an assessment as a new file. An existing file is never changed: it may hold edits."""

import os
import re

from change_impact.problems import escape_text
from change_impact.validation import PathLike

# Names that Windows gives to devices, also with an extension or with spaces after the name.
_DEVICE = re.compile(
    r"(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[1-9\u00b9\u00b2\u00b3]) *([.:].*)?", re.IGNORECASE
)
_FORBIDDEN = re.compile(r'[<>:"|?*\\/\x00-\x1f]')


class OutputFileError(Exception):
    """The file cannot be written. The message is safe to display."""


def check_output_path(path: PathLike) -> None:
    """Raise OutputFileError if a new file cannot have this path. This creates nothing.

    The rules for names are the same on every system.
    """
    shown = escape_text(str(path))
    name = os.path.basename(path)
    if _DEVICE.fullmatch(name):
        raise OutputFileError(f"The name {shown} is reserved by Windows. Choose another name.")
    if os.path.lexists(path):
        raise _exists(shown)
    if not name:
        raise OutputFileError("The output path has no file name.")
    if _FORBIDDEN.search(name) or name[-1] in ". ":
        raise OutputFileError(
            f"The name of the output file {shown} does not work on every system. Leave out the "
            r'characters < > : " | ? * \ and control characters, and a dot or space at the end.'
        )
    if not os.path.isdir(os.path.dirname(os.path.abspath(path))):
        raise OutputFileError(f"The folder of the output file {shown} does not exist.")


def save_new_file(path: PathLike, text: str) -> None:
    """Write the text to a new file as UTF-8, or leave nothing behind and raise OutputFileError."""
    shown = escape_text(str(path))
    content = text.encode()
    if os.path.lexists(path):  # on Windows, mode "x" would follow a link without a target
        raise _exists(shown)
    created = False
    try:
        with open(path, "xb") as file:  # fails if the file exists
            created = True
            file.write(content)
    except FileExistsError as error:
        raise _exists(shown) from error
    except (OSError, KeyboardInterrupt) as error:
        left = _remove(path) if created else ""
        if isinstance(error, KeyboardInterrupt):
            raise KeyboardInterrupt(left) from None
        message = f"The file {shown} could not be written ({type(error).__name__}). {left}"
        raise OutputFileError(message.rstrip()) from error


def _exists(shown: str) -> OutputFileError:
    return OutputFileError(
        f"The output path {shown} already exists. It was not changed. Choose another name."
    )


def _remove(path: PathLike) -> str:
    """Remove the incomplete file. Return what the user must know if that fails."""
    try:
        os.unlink(path)
    except OSError:
        return f"The incomplete file {escape_text(str(path))} could not be removed; delete it."
    return ""
