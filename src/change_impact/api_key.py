"""Finds the API key in the environment, or in the file .env in the current folder."""

import os

from dotenv import dotenv_values

VARIABLE = "ANTHROPIC_API_KEY"
KEY_FILE = ".env"


class ApiKeyError(Exception):
    """There is no key to use. The message is safe to display and never contains a key."""


def find_api_key() -> str:
    """Return the key, or raise ApiKeyError. Nothing else in .env is used."""
    key = os.environ.get(VARIABLE, "").strip() or _read_key_file()
    if not key:
        raise ApiKeyError(
            f"There is no API key. Set {VARIABLE} in the environment, or copy .env.example to "
            f"{KEY_FILE} in the current folder and add your key there."
        )
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ApiKeyError(
            f"The value of {VARIABLE} has characters that a key cannot have. Copy the key again; "
            f"see .env.example."
        )
    return key


def _read_key_file() -> str:
    try:
        # Without interpolation, a value cannot pull in other environment variables.
        values = dotenv_values(KEY_FILE, interpolate=False, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise ApiKeyError(
            f"The file {KEY_FILE} could not be read ({type(error).__name__}). Save it as plain "
            f"text in UTF-8, with {VARIABLE} as in .env.example."
        ) from None
    return (values.get(VARIABLE) or "").strip()
