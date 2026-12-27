"""All settings for the AI model in one place, and the notice about what is sent to it."""

import math
from fractions import Fraction

MODEL = "claude-opus-5-6"
EFFORT = "medium"
MAX_OUTPUT_TOKENS = 16_000  # thinking counts too
TIMEOUT_SECONDS = 180
MAX_RETRIES = 1
MAX_WAIT_SECONDS = 10  # before the retry; if the service asks for more, there is no retry

API_HOST = "api.anthropic.com"
RETENTION_DAYS = 30

# US dollars per million tokens, from docs/claude-api-notes.md on 2026-12-27.
INPUT_PRICE = 4
OUTPUT_PRICE = 20

# Estimates for the notice, not measured: the tokens of a sample request, and the most that the
# largest file can have together with the instructions.
USUAL_INPUT_TOKENS = 2_500
USUAL_OUTPUT_TOKENS = 2_000
HIGHEST_INPUT_TOKENS = 22_500


def cost_in_dollars(input_tokens: int, output_tokens: int) -> Fraction:
    return Fraction(input_tokens * INPUT_PRICE + output_tokens * OUTPUT_PRICE, 1_000_000)


def describe_sending(texts: list[str]) -> str:
    """Return what the user must know before these texts are sent, with one call for each.

    Whoever sends a text must show this first and get the user's agreement.
    """
    size = sum(len(text.encode()) for text in texts)
    files = "file" if len(texts) == 1 else f"{len(texts)} files"
    usual = len(texts) * cost_in_dollars(USUAL_INPUT_TOKENS, USUAL_OUTPUT_TOKENS)
    highest = (
        len(texts) * (MAX_RETRIES + 1) * cost_in_dollars(HIGHEST_INPUT_TOKENS, MAX_OUTPUT_TOKENS)
    )
    return (
        f"The complete text of the {files} ({size:,} bytes) will be sent to Anthropic "
        f"({API_HOST}), to be read by the AI model {MODEL}.\n"
        f"Anthropic keeps the data for {RETENTION_DAYS} days.\n"
        f"Expected cost: usually about {_round_up(usual)}, at most about {_round_up(highest)}.\n"
        "The product data and the file name are not sent."
    )


def _round_up(dollars: Fraction) -> str:
    return f"${math.ceil(dollars * 20) / 20:.2f}"  # to the next 5 cents
