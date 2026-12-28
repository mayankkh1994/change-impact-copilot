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

# The same for the optional paragraph in the summary of an assessment. The most is one token for
# each character of the largest facts (20 changes with the longest part numbers), and 2,500 for
# the instructions and the answer format.
SUMMARY_EFFORT = "low"
SUMMARY_MAX_OUTPUT_TOKENS = 4_000
SUMMARY_USUAL_INPUT_TOKENS = 2_500
SUMMARY_USUAL_OUTPUT_TOKENS = 1_000
SUMMARY_HIGHEST_INPUT_TOKENS = 8_500


def cost_in_dollars(input_tokens: int, output_tokens: int) -> Fraction:
    return Fraction(input_tokens * INPUT_PRICE + output_tokens * OUTPUT_PRICE, 1_000_000)


def describe_sending(texts: list[str], pasted: bool = False) -> str:
    """Return what the user must know before these texts are sent, with one call for each.

    The texts are from files, unless they were pasted.

    Whoever sends a text must show this first and get the user's agreement.
    """
    size = sum(len(text.encode()) for text in texts)
    files = "file" if len(texts) == 1 else f"{len(texts)} files"
    source = "pasted text" if pasted else f"text of the {files}"
    not_sent = "product data is" if pasted else "product data and the file name are"
    usual = len(texts) * cost_in_dollars(USUAL_INPUT_TOKENS, USUAL_OUTPUT_TOKENS)
    highest = (
        len(texts) * (MAX_RETRIES + 1) * cost_in_dollars(HIGHEST_INPUT_TOKENS, MAX_OUTPUT_TOKENS)
    )
    return (
        f"The complete {source} ({size:,} bytes) will be sent to Anthropic "
        f"({API_HOST}), to be read by the AI model {MODEL}.\n"
        f"Anthropic keeps the data for {RETENTION_DAYS} days.\n"
        f"Expected cost: usually about {_round_up(usual)}, at most about {_round_up(highest)}.\n"
        f"The {not_sent} not sent."
    )


def describe_sending_facts(facts: str | None = None) -> str:
    """Return what the user must know before the facts of an assessment are sent.

    Whoever sends them must show this first and get the user's agreement. Without `facts` in the
    notice, the caller must show them next to it.
    """
    usual = cost_in_dollars(SUMMARY_USUAL_INPUT_TOKENS, SUMMARY_USUAL_OUTPUT_TOKENS)
    highest = (MAX_RETRIES + 1) * cost_in_dollars(
        SUMMARY_HIGHEST_INPUT_TOKENS, SUMMARY_MAX_OUTPUT_TOKENS
    )
    shown = ".\n"
    if facts is not None:
        shown = ":\n" + "".join(f"  {line}\n" for line in facts.splitlines())
    return (
        f"These facts will be sent to Anthropic ({API_HOST}), where the AI model {MODEL} writes a "
        f"paragraph for the summary{shown}"
        "They contain product data: part numbers and counts. No description, title, path or text "
        "of a change request is sent.\n"
        f"Anthropic keeps the data for {RETENTION_DAYS} days.\n"
        f"Expected cost: usually about {_round_up(usual, 1)}, at most about "
        f"{_round_up(highest, 1)}."
    )


def _round_up(dollars: Fraction, cents: int = 5) -> str:
    return f"${math.ceil(dollars * 100 / cents) * cents / 100:.2f}"
