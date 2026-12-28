"""What the reader needs from an AI model: text in, answer and usage out."""

from dataclasses import dataclass
from typing import Literal, Protocol

from change_impact.model_answer import ModelAnswer
from change_impact.model_settings import cost_in_dollars

ErrorKind = Literal[
    "key_refused",
    "model_not_allowed",
    "limit_reached",
    "request_refused",
    "service_problem",
    "timeout",
    "no_connection",
    "declined",
    "cut_off",
    "unusable",
]


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int
    output_tokens: int

    def __str__(self) -> str:
        cost = float(cost_in_dollars(self.input_tokens, self.output_tokens))
        return (
            f"Tokens used: {self.input_tokens:,} input, {self.output_tokens:,} output. "
            f"Estimated cost: ${cost:.3f}."
        )


@dataclass(frozen=True, slots=True)
class ModelReply:
    answer: ModelAnswer
    usage: Usage | None = None
    request_id: str | None = None


class ModelError(Exception):
    """The model gave no answer that can be used. `message` is safe to display."""

    def __init__(
        self,
        kind: ErrorKind,
        message: str,
        usage: Usage | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.usage = usage
        self.request_id = request_id


class ModelClient(Protocol):
    def read(self, text: str) -> ModelReply:
        """Send the text to the model. Raise ModelError if there is no usable answer."""
