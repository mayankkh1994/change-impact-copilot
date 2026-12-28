"""Compares what the real model reads in the three sample change requests with `expected/`.

Run it by hand from the project folder: `python scripts/live_check.py`. It sends the three
synthetic requests to Anthropic, which costs money, so it asks first. Pytest never runs it.
"""

import json
import sys
import tempfile
from pathlib import Path

from change_impact.api_key import ApiKeyError, find_api_key
from change_impact.cli import EXIT_CANCELLED, ask_to_send
from change_impact.model_client import ModelClient, Usage
from change_impact.model_settings import describe_sending
from change_impact.request_file import read_request_file
from change_impact.request_reader import Reading, read_request
from change_impact.storage import ImportData, read_current_import, save_import
from change_impact.validation import validate_files

SAMPLE_DATA = Path(__file__).parent.parent / "sample-data"
REQUESTS = ("ECR-001", "ECR-002", "ECR-003")


def to_expected_format(reading: Reading) -> dict:
    """Return the reading with the fields of the files in `expected/`."""
    impact = reading.impact
    found = {
        "start_part": None,
        "removed_parts": [],
        "added_parts": [],
        "revised_parts": [],
        "affected_parts": [],
        "affected_documents": [],
        "missing_information": reading.missing_information,
    }
    if impact is not None:
        found |= {
            "start_part": impact.changes[0].start_part,
            "removed_parts": [part.part_number for part in impact.removed_parts],
            "added_parts": [part.part_number for part in impact.added_parts],
            "revised_parts": [part.part_number for part in impact.revised_parts],
            "affected_parts": [item.part.part_number for item in impact.affected_parts],
            "affected_documents": [item.document_id for item in impact.affected_documents],
        }
    return found


def load_sample_import() -> ImportData:
    files = validate_files(*(SAMPLE_DATA / f"{name}.csv" for name in ("parts", "bom", "documents")))
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / "sample.db"
        save_import(database, files)
        return read_current_import(database)


def check_requests(texts: dict[str, str], client: ModelClient) -> bool:
    """Read each request once and print every difference. Return whether there is none."""
    data = load_sample_import()
    all_equal = True
    total = Usage(0, 0)
    for name, text in texts.items():
        result = read_request(text, data, client)
        if result.reading is None:
            differences = [f"not read: {result.error.message}"]
        else:
            expected = json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))
            differences = compare(expected, to_expected_format(result.reading))
        print(f"{name}: {'DIFFERENT' if differences else 'as expected'}")
        for difference in differences:
            print(f"  {difference}")
        if result.usage is None:
            print("  Tokens used: not known")
        else:
            print(f"  {result.usage}")
            total = Usage(
                total.input_tokens + result.usage.input_tokens,
                total.output_tokens + result.usage.output_tokens,
            )
        all_equal = all_equal and not differences
    print(f"All requests: {total}")
    return all_equal


def compare(expected: dict, found: dict) -> list[str]:
    return [
        f"{field}: expected {json.dumps(expected.get(field))}, found {json.dumps(found.get(field))}"
        for field in expected | found
        if field not in expected or field not in found or expected[field] != found[field]
    ]


def main(client: ModelClient | None = None) -> int:
    """`client` replaces the real one in tests."""
    sending = False
    try:
        texts = {
            name: read_request_file(SAMPLE_DATA / "change-requests" / f"{name}.md")
            for name in REQUESTS
        }
        if client is None:
            from change_impact.anthropic_client import AnthropicClient

            client = AnthropicClient(find_api_key())
        print(describe_sending(list(texts.values())), file=sys.stderr)
        agreed = ask_to_send()
        if not agreed:
            advice = " Run this in a terminal, where it can ask you." if agreed is None else ""
            print(f"Nothing was sent.{advice}", file=sys.stderr)
            return 1
        sending = True
        return 0 if check_requests(texts, client) else 1
    except ApiKeyError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        sent = "Some texts may already have been sent." if sending else "Nothing was sent."
        print(f"Cancelled. {sent}", file=sys.stderr)
        return EXIT_CANCELLED


if __name__ == "__main__":
    sys.exit(main())
