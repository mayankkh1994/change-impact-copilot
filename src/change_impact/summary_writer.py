"""Adds one optional paragraph to an assessment, worded by the model and checked by code."""

import logging
from dataclasses import dataclass, replace

from change_impact.assessment import Assessment
from change_impact.model_client import ModelClient, ModelError, Usage
from change_impact.model_settings import describe_sending_facts
from change_impact.problems import show_text
from change_impact.storage import ImportData
from change_impact.summary_wording import RefusedWordingError, check_wording

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SummaryResult:
    """The assessment with the paragraph, or unchanged and with the reason."""

    assessment: Assessment
    error: str | None
    """Why there is no paragraph. It is safe to display."""
    usage: Usage | None


def list_facts(assessment: Assessment) -> str:
    """Return the only text of an assessment that is sent to the model, one fact on each line."""
    return "\n".join(f"{fact.mark}: {fact}" for fact in assessment.facts)


def describe_sending_summary(assessment: Assessment) -> str:
    """Return the notice to show before `add_ai_summary`, with exactly what will be sent."""
    return describe_sending_facts(list_facts(assessment))


def add_ai_summary(assessment: Assessment, data: ImportData, client: ModelClient) -> SummaryResult:
    """Let the model word the facts, and add the text if it passes every check.

    `data` is the import that the assessment was made with. This sends the facts to the model
    without asking. The caller must first show the notice from `describe_sending_summary` and get
    the user's agreement.
    """
    if not assessment.complete:
        raise ValueError("an incomplete assessment has nothing to word")
    if data.number != assessment.import_number:
        raise ValueError("the data is not the import of the assessment")
    usage = None
    try:
        reply = client.word_summary(list_facts(assessment))
        usage, request_id = reply.usage, reply.request_id
        check_wording(reply.answer.text, {fact.mark for fact in assessment.facts}, data)
    except ModelError as error:
        kind, message = error.kind, error.message
        usage, request_id = error.usage, error.request_id
    except RefusedWordingError as error:
        kind, message = "refused_wording", f"The AI's wording was discarded, because {error}."
    else:
        logger.info("Summary worded, request %s", show_text(request_id or "unknown"))
        return SummaryResult(replace(assessment, ai_summary=reply.answer.text), None, usage)

    shown_id = show_text(request_id or "unknown")
    logger.info("Summary not worded: %s, request %s", kind, shown_id)
    if request_id:
        message += f" Request ID: {shown_id}"
    return SummaryResult(assessment, message, usage)
