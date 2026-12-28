"""Hand-written model answers, for the tests and for `demo_web.py`.

They show how our code handles an answer, not how a model reads.
"""

from pathlib import Path

from change_impact.model_answer import ModelAnswer
from change_impact.model_client import ModelReply, Usage
from change_impact.summary_wording import SummaryAnswer

SAMPLE_DATA = Path(__file__).parent.parent / "sample-data"

NOT_STATED = {"status": "not_stated", "part_number": None, "quote": None}
NO_TEXT = {"status": "not_stated", "quote": None}
USAGE = Usage(2500, 2000)
SUMMARY_USAGE = Usage(1000, 800)
WORDED = (
    "The proposal is to [F1]. This reaches [F2], among them the [F3]. The related papers are "
    "[F4], and the draft still has [F5]."
)
WORDED_WITHOUT_QUESTIONS = (
    "The proposal is to [F1]. This reaches [F2], among them the [F3]. The related papers are [F4]."
)


def request_text(name):
    return (SAMPLE_DATA / "change-requests" / f"{name}.md").read_bytes().decode()


def named(part_number, quote=None):
    return {"status": "stated", "part_number": part_number, "quote": quote or part_number}


def unclear(quote=None, part_number=None):
    return {"status": "unclear", "part_number": part_number, "quote": quote}


def everywhere(quote):
    return {"status": "everywhere", "part_number": None, "quote": quote}


def said(quote, status="stated"):
    return {"status": status, "quote": quote}


def change(kind, quote, part, replacement=NOT_STATED, assembly=NOT_STATED):
    return {
        "kind": kind,
        "quote": quote,
        "part": part,
        "replacement": replacement,
        "assembly": assembly,
    }


def answer(*changes, reason=NO_TEXT, effectivity=NO_TEXT, existing_stock=NO_TEXT, other=()):
    return {
        "changes": list(changes),
        "reason": reason,
        "effectivity": effectivity,
        "existing_stock": existing_stock,
        "other_changes": list(other),
    }


WIRE_QUOTE = "In AS-1100, replace WB-4201 with WB-4202."
ECR_001 = answer(
    change(
        "replace",
        WIRE_QUOTE,
        named("WB-4201", "replace WB-4201"),
        named("WB-4202", "with WB-4202"),
        named("AS-1100", "In AS-1100"),
    ),
    reason=said("Reduce material cost."),
    effectivity=said("Lots started on or after 2027-04-01."),
    existing_stock=said("Use up gold wire inventory."),
)
ECR_002 = answer(
    change(
        "replace",
        "switch to the new mold compound",
        NOT_STATED,
        unclear("the new mold compound"),
    ),
    reason=said("We are seeing delamination on some lots."),
    effectivity=said("as soon as possible", "unclear"),
)
ECR_003 = answer(
    change("revise", "Revise PK-6001 from B to C.", named("PK-6001", "Revise PK-6001")),
    reason=said("Customer scanners cannot read the label in its current position."),
    effectivity=said("Shipments from 2027-02-01."),
    existing_stock=said("Use up revision B reels."),
)
SAMPLE_ANSWERS = {"ECR-001": ECR_001, "ECR-002": ECR_002, "ECR-003": ECR_003}


class FakeClient:
    """Gives fixed answers in order, and keeps the texts and facts it was given."""

    def __init__(self, *answers, request_id="req_fake"):
        self.answers = list(answers)
        self.request_id = request_id
        self.texts = []
        self.facts = []

    def read(self, text):
        self.texts.append(text)
        return ModelReply(ModelAnswer.model_validate(self._next()), USAGE, self.request_id)

    def word_summary(self, facts):
        self.facts.append(facts)
        return ModelReply(SummaryAnswer(text=self._next()), SUMMARY_USAGE, self.request_id)

    def _next(self):
        following = self.answers.pop(0)
        if isinstance(following, BaseException):
            raise following
        return following
