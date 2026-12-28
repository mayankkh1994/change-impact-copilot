# Claude API notes

Facts for features 003 and 004, taken from Anthropic's documentation on 2026-12-27. Use these instead of memory, and check the documentation for anything not listed.

| Topic | Fact |
|---|---|
| SDK | `anthropic` for Python, 2.25.0 is the newest on PyPI |
| Model | `claude-opus-5-6`: 1M context, $4 per million input tokens, $20 per million output tokens. Keep the model name in one setting |
| Data retention | This model needs 30-day data retention at Anthropic. Tell the user that the text leaves the computer |
| Credentials | `anthropic.Anthropic()` reads `ANTHROPIC_API_KEY` from the environment. The SDK does not read `.env` files by itself |
| Structured output | `client.messages.parse(model=..., max_tokens=..., system=..., messages=[...], output_format=PydanticModel)`; the result is in `response.parsed_output` |
| Schema limits | Objects need fixed keys. String lengths are not enforced by the API, so check them in our code |
| Thinking | Always on for this model. Leave out `thinking`; `disabled` and `budget_tokens` give a 400. Thinking counts as output tokens, so leave room in `max_tokens` |
| Effort | `output_config={"effort": "low" to "max"}`, default `medium`. Set it explicitly |
| Not accepted | `temperature`, `top_p`, `top_k`, prefilled answers, forced `tool_choice` |
| Stop reasons | Use the result only when `stop_reason == "end_turn"`. Others include `max_tokens` (cut off), `refusal`, and `schema_enforcement_failed` (discard it; a new try can succeed) |
| `parse()` errors | Raises `pydantic.ValidationError` or a JSON error on cut-off output, but not on an empty reply |
| Retries and time | The SDK retries by itself (`max_retries`, default 2). Default timeout is 10 minutes. Total time can reach timeout x (retries + 1). Do not add another retry loop for network errors |
| Error classes | `AuthenticationError`, `PermissionDeniedError`, `NotFoundError`, `RateLimitError`, `BadRequestError`, `APIStatusError`, `APITimeoutError`, `APIConnectionError`. Catch the specific ones first |
| Usage | `response.usage.input_tokens` and `output_tokens`; `response._request_id` helps support requests |

Not used for now: the beta `fallbacks` option, which lets another model answer after a refusal. A refusal is shown to the user as a clear error instead.
