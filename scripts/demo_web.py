"""Starts the real web page with hand-written sample answers in place of the AI.

Run it from the project folder: `python scripts/demo_web.py`. It needs no key and sends nothing.
It uses a new temporary database, so import the files of `sample-data/` first.
"""

import argparse
import sys
import tempfile
from pathlib import Path

from sample_answers import (
    SAMPLE_ANSWERS,
    WORDED,
    WORDED_WITHOUT_QUESTIONS,
    request_text,
)

from change_impact.cli import EXIT_CANCELLED
from change_impact.model_answer import ModelAnswer
from change_impact.model_client import ModelError, ModelReply
from change_impact.summary_wording import SummaryAnswer
from change_impact.web.server import PortError, serve

BANNER = "Demo with sample answers: they were written by hand, and nothing is sent to an AI."
SAMPLE_FACT = "F1: replace WB-4201 with WB-4202 in AS-1100"


class SampleClient:
    """Knows the three sample requests, and the facts of ECR-001 with and without questions."""

    def read(self, text: str) -> ModelReply[ModelAnswer]:
        for name, answer in SAMPLE_ANSWERS.items():
            if _without_layout(text) == _without_layout(request_text(name)):
                return ModelReply(ModelAnswer.model_validate(answer))
        raise ModelError(
            "unusable",
            f"This demo has sample answers only for {', '.join(SAMPLE_ANSWERS)}, exactly as in "
            "sample-data/change-requests. Nothing was sent.",
        )

    def word_summary(self, facts: str) -> ModelReply[SummaryAnswer]:
        lines = facts.splitlines()
        answers = {4: WORDED_WITHOUT_QUESTIONS, 5: WORDED}
        if lines[0] == SAMPLE_FACT and len(lines) in answers:
            return ModelReply(SummaryAnswer(text=answers[len(lines)]))
        raise ModelError(
            "unusable",
            "This demo has a sample paragraph only for the change of ECR-001. Nothing was sent.",
        )


def _without_layout(text: str) -> str:
    return text.replace("\r\n", "\n").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the web page with sample answers.")
    parser.add_argument("--port", type=int, default=8000, help="0 chooses a free port")
    port = parser.parse_args().port
    with tempfile.TemporaryDirectory(prefix="change-impact-demo-") as folder:
        try:
            serve(
                str(Path(folder) / "demo.db"),
                port,
                find_key=lambda: "no key is used",
                make_client=lambda _: SampleClient(),
                banner=BANNER,
            )
        except PortError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        except KeyboardInterrupt as interrupt:
            print(interrupt, file=sys.stderr)
    return EXIT_CANCELLED


if __name__ == "__main__":
    sys.exit(main())
