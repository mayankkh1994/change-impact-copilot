"""The paragraph worded by AI (R9)."""

import pytest
from sample_answers import ECR_002, SUMMARY_USAGE, WORDED, request_text

from change_impact.model_client import ModelError
from change_impact.model_settings import describe_sending_facts
from change_impact.summary_writer import list_facts
from web.conftest import HeldClient, wait_for_outcome

ADD = "Add a paragraph worded by AI"
SECTIONS = ("changes", "questions", "warnings", "points", "parts", "documents")
COMPLETE = "The assessment is complete without the paragraph."


@pytest.fixture
def ask(check_wire):
    """Return the result page and the page before sending its facts."""

    def run(web):
        result = check_wire(web)
        return result, web.browser.submit(result, ADD)

    return run


def test_ac9_1_the_page_before_sending(ready, ask):
    web = ready(WORDED)
    _, page = ask(web)
    facts = list_facts(web.workspace.list_results()[0].assessment)
    assert page.root.one("pre").raw_text == facts
    shown = [item.text for item in page.main.all("li")]
    notice = describe_sending_facts(facts).splitlines()
    assert shown == [line for line in notice if line.strip() not in facts.splitlines()]
    assert len(notice) == len(shown) + len(facts.splitlines())
    assert "They contain product data: part numbers and counts." in page.text
    assert not web.sent()
    web.browser.submit(page, "Send")
    assert web.client.facts == [facts] and not web.client.texts


def test_ac9_2_a_paragraph_that_passes(ready, ask):
    web = ready(WORDED)
    result, page = ask(web)
    before = web.browser.client.get(result.link("Download the draft")).text
    after = web.browser.submit(page, "Send")
    assert after.path == result.path
    box = after.root.one("div", id="paragraph")
    assert "AI wording: The proposal is to replace WB-4201 with WB-4202 in AS-1100." in box.text
    assert "If the paragraph and the list above it differ, the list counts." in box.text
    bold = [item.text for item in box.all("strong")]
    assert bold[1:] == [str(item) for item in web.workspace.list_results()[0].assessment.facts]
    assert str(SUMMARY_USAGE) in after.text
    assert not after.has_button(ADD)  # AC9.4
    for section in SECTIONS:
        assert after.section(section).raw_text == result.section(section).raw_text
    download = web.browser.client.get(after.link("Download the draft")).text
    start, _, rest = download.partition("\n\nAI wording: ")
    assert rest and before.startswith(start)
    assert before.endswith(rest[rest.index("\n\n## 2.") :])


def test_ac9_3_a_refusal(ready, ask):
    web = ready(WORDED)
    result, page = ask(web)
    after = web.browser.submit(page, "Do not send")
    assert after.path == result.path and after.html == result.html
    assert web.browser.submit(page, "Send").status == 404
    assert not web.sent()


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        (ModelError("timeout", "There was no answer in time."), "There was no answer in time."),
        (WORDED + " It is approved.", "The AI's wording was discarded, because"),
        (RuntimeError("secret detail"), "may already have been sent to Anthropic"),
    ],
)
def test_ac9_3_a_failure(ready, ask, problem, message):
    web = ready(problem, WORDED)
    result, page = ask(web)
    before = web.browser.client.get(result.link("Download the draft")).content
    after = web.browser.submit(page, "Send")
    assert after.path == result.path and after.status == 200
    assert message in after.text and COMPLETE in after.text
    assert "approved" not in after.text and "secret" not in after.html
    assert web.browser.client.get(result.link("Download the draft")).content == before
    second = web.browser.submit(web.browser.submit(after, ADD), "Send")
    assert "AI wording:" in second.text and COMPLETE not in second.text


def test_ac9_3_the_key_disappears(ready, ask):
    web = ready(WORDED)
    _, page = ask(web)
    web.key = None
    after = web.browser.submit(page, "Send")
    assert "There is no API key" in after.text and "Nothing was sent." in after.text
    assert not web.sent()


def test_ac9_4_when_it_is_not_offered(ready, check_wire, prepare):
    web = ready(ECR_002, key=None)
    page = check_wire(web)
    assert not page.has_button(ADD)
    assert "A paragraph worded by AI needs an API key." in page.text
    assert "The assessment is complete without it." in page.text
    assert web.browser.post(f"{page.path}/paragraph").path == page.path

    web.key = "fake-key"
    unclear = web.browser.submit(prepare(web, request_text("ECR-002")), "Send")
    assert not unclear.has_button(ADD) and "worded by AI" not in unclear.text
    assert web.browser.post(f"{unclear.path}/paragraph").path == unclear.path
    assert not web.client.facts


def test_prepared_twice_but_added_once(ready, ask):
    web = ready(WORDED)
    result, first = ask(web)
    second = web.browser.submit(result, ADD)
    web.browser.submit(first, "Send")
    after = web.browser.submit(second, "Send")
    assert after.path == result.path and "AI wording:" in after.text
    assert len(web.sent()) == 1


def test_r5_applies_to_the_facts_too(ready, ask, short_wait):
    web = ready(client=HeldClient(WORDED))
    result, page = ask(web)
    running = web.browser.submit(page, "Send")
    assert running.heading == "AI paragraph for a summary"
    assert web.browser.submit(page, "Send").path == running.path
    assert "AI wording:" not in web.browser.get(result.path).text
    web.client.release.set()
    assert wait_for_outcome(web, running).path == result.path
    assert len(web.sent()) == 1
