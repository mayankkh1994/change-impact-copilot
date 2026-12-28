"""Turns results into HTML. The templates escape everything, and nothing here is marked as HTML
without going through `escape` first.
"""

from datetime import datetime
from itertools import groupby

from jinja2 import Environment, PackageLoader, StrictUndefined
from markupsafe import Markup, escape

from change_impact.assessment import MAX_NAMED, Assessment, SummaryFact, name_type
from change_impact.assessment_report import (
    describe_change,
    describe_fact,
    describe_requested_change,
    describe_summary_line,
    list_other_evidence,
    show_quote,
)
from change_impact.impact import NumberedChange
from change_impact.model_answer import Fact, RequestChange
from change_impact.model_settings import describe_sending, describe_sending_facts
from change_impact.problems import escape_text
from change_impact.request_report import list_warnings
from change_impact.summary_wording import fill_marks
from change_impact.web.jobs import JobKind
from change_impact.web.workspace import MAX_RESULTS, Preparation

JOB_NAMES: dict[JobKind, str] = {
    "import": "Import of three files",
    "check": "Check of part numbers",
    "reading": "Reading of a written request by AI",
    "paragraph": "AI paragraph for a summary",
}
# Where the page has the full list of a point that names only its first items.
FULL_LISTS = {
    "finished_goods": "the changes and the affected parts below include them all",
    "automotive_parts": "the changes and the affected parts below include them all",
    "parts_not_released": "the changes and the affected parts below include them all",
    "qualification_documents": "the affected documents below include them all",
    "unused_part_numbers": "the section about the changes lists them all",
}


class Renderer:
    def __init__(self, banner: str | None) -> None:
        self._environment = Environment(
            loader=PackageLoader("change_impact.web"),
            autoescape=True,
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self._environment.filters |= {
            "visible": escape_text,
            "code": show_code,
            "time": show_time,
            "count": lambda number: f"{number:,}",
            "words": lambda name: escape_text(name.replace("_", " ")),
            "type_name": name_type,
            "sentence": lambda text: text[:1].upper() + text[1:],
            "summary_line": show_summary_line,
            "change": show_change,
            "requested_change": show_requested_change,
            "statement": show_statement,
            "quote": lambda quote: Markup(show_quote(quote, show_data)),  # noqa: S704
            "other_evidence": list_other_evidence,
            "warnings": collect_warnings,
            "paragraph": show_paragraph,
        }
        self._environment.globals |= {
            "banner": banner,
            "job_names": JOB_NAMES,
            "full_lists": FULL_LISTS,
            "max_named": MAX_NAMED,
            "max_results": MAX_RESULTS,
        }

    def render(self, template: str, **context: object) -> str:
        return self._environment.get_template(template).render(context)


# These return HTML. Only fixed words and what `show_code` and `show_data` made safe is in it.


def show_code(text: str) -> Markup:
    return Markup("<code>{}</code>").format(escape_text(text))


def show_data(text: str) -> Markup:
    return Markup('<span class="data">{}</span>').format(escape_text(text))


def show_fact(fact: SummaryFact) -> Markup:
    return Markup(fact.fill(show_code))  # noqa: S704


def show_summary_line(fact: SummaryFact, complete: bool) -> Markup:
    return Markup(describe_summary_line(fact, complete, show_code))  # noqa: S704


def show_change(change: NumberedChange) -> Markup:
    return Markup(describe_change(change, show_code))  # noqa: S704


def show_requested_change(change: RequestChange) -> Markup:
    return Markup(describe_requested_change(change, show_code))  # noqa: S704


def show_statement(fact: Fact) -> Markup:
    return Markup(describe_fact(fact, show_data))  # noqa: S704


def show_paragraph(assessment: Assessment) -> Markup:
    facts = {
        fact.mark: str(Markup("<strong>{}</strong>").format(show_fact(fact)))
        for fact in assessment.facts
    }
    return Markup(fill_marks(str(escape(assessment.ai_summary)), facts))  # noqa: S704


# These return text, which the templates escape.


def show_time(time: datetime) -> str:
    return f"{time:%Y-%m-%d %H:%M:%S} UTC"


def collect_warnings(assessment: Assessment) -> list[str]:
    if assessment.reading is not None:
        return list_warnings(assessment.reading)
    return assessment.impact.warnings


def show_request_text(text: str) -> tuple[str, int]:
    """Return the text with invisible characters escaped, and how many there are.

    Line breaks and tabs stay as they are.
    """
    count = 0
    pieces: list[str] = []
    for is_layout, group in groupby(text.replace("\r\n", "\n"), key=lambda one: one in "\n\t"):
        piece = "".join(group)
        if not is_layout:
            count += sum(escape_text(character) != character for character in piece)
            piece = escape_text(piece)
        pieces.append(piece)
    return "".join(pieces), count


def list_notice(preparation: Preparation) -> list[str]:
    """Return the notice about sending in lines. The page itself shows the text or the facts."""
    if preparation.result is None:
        return describe_sending([preparation.text], pasted=preparation.pasted).splitlines()
    return describe_sending_facts().splitlines()
