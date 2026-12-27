"""Giving a written request, and the page before anything is sent (AC4.1, AC4.2, R5)."""

import threading

import pytest
from sample_answers import ECR_001, ECR_002, FakeClient, request_text

from change_impact.model_settings import describe_sending
from web.conftest import NO_KEY, HeldClient, wait_for_outcome

SHOW = "Show what will be sent"
TEXT = request_text("ECR-001")


def give(web, text="", file=None):
    files = {} if file is None else {"file": file}
    return web.browser.submit(web.browser.get("/"), SHOW, {"text": text}, files)


@pytest.mark.parametrize(
    ("text", "file", "message"),
    [
        ("", None, "Choose a file, or paste the text"),
        (" \r\n ", None, "Choose a file, or paste the text"),
        ("some text", ("a.md", b"other text"), "but not both"),
        ("a" * 20_001, None, "The pasted text is larger than the limit of 20,000 bytes"),
        ("\u00e9" * 10_001, None, "The pasted text is larger than"),
        (
            "a\0b",
            None,
            "The pasted text has a NUL character, which is not text. Copy the text again",
        ),
        ("", ("C:\\x\\a.md", b""), "The change request a.md is empty"),
        ("", ("a.md", b"a" * 20_001), "The change request a.md is larger than"),
        ("", ("a.md", b"a\0b"), "The change request a.md is not a UTF-8 text file"),
        ("", ("a.md", b"caf\xe9"), "The change request a.md is not a UTF-8 text file"),
        ("", ("a\u202eb.md", b"\0"), r"The change request a\u202eb.md is not a UTF-8"),
        ("", ("", b"text"), None),
    ],
)
def test_ac4_1_checks_before_anything_is_sent(ready, text, file, message):
    web = ready(ECR_001)
    page = give(web, text, file)
    if message is None:  # a file without a name is still a file
        assert page.heading == "Check what will be sent"
    else:
        assert page.status == 422
        assert message in page.root.one("div", id="errors").text
        if "\0" not in text:  # HTML has no way to show this character
            assert page.root.one("textarea").raw_text == text.replace("\r\n", "\n")
    assert not web.sent()


def test_ac4_1_line_ends_do_not_count_twice(ready):
    web = ready(ECR_001)
    text = "a\n" * 10_000  # 20,000 bytes, but a browser sends 30,000
    page = give(web, text)
    assert page.heading == "Check what will be sent"
    assert "20,000 bytes" in page.text


def test_ac4_2_without_a_key(ready):
    web = ready(ECR_001, key=None)
    old = web.browser.get("/")
    assert NO_KEY in old.text
    assert "Entering part numbers works without a key" in old.text
    assert not old.has_button(SHOW) and old.has_button("Find what is affected")
    sent = web.browser.post("/requests", {"text": TEXT}, {"file": ("", b"")})
    assert sent.status == 409 and NO_KEY in sent.text
    web.key = "fake-key"
    page = web.browser.get("/")
    assert page.has_button(SHOW) and NO_KEY not in page.text
    assert "fake-key" not in page.html


def test_ac4_2_a_key_that_disappears(ready, prepare):
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    web.key = None
    failed = web.browser.submit(page, "Send")
    assert NO_KEY in failed.text and "Nothing was sent." in failed.text
    assert not web.sent()
    web.key = "fake-key"
    again = web.browser.submit(failed, "Prepare the same text again")
    assert web.browser.submit(again, "Send").heading == "Draft impact assessment"


def test_ac5_1_the_page_before_sending(ready):
    web = ready(ECR_001)
    content = TEXT.replace("\r\n", "\n").encode()
    page = give(web, file=("ECR-001.md", content))
    assert page.root.one("pre").raw_text == content.decode()
    notice = [item.text for item in page.main.all("li")]
    assert notice == describe_sending([content.decode()]).splitlines()
    assert "Nothing has been sent yet." in page.text
    assert "checked against import 1" in page.text
    assert page.has_button("Send") and page.has_button("Do not send")
    assert not web.sent()

    pasted = give(web, "Replace A")
    assert "The complete pasted text (9 bytes) will be sent to Anthropic" in pasted.text
    assert "The product data is not sent." in pasted.text


def test_ac5_2_invisible_characters(ready):
    web = ready(ECR_001)
    text = "\n\tReplace\u200b A\x07\r\nwith\u3164B\\ \U000e0041 now\rx"
    page = give(web, file=("a.md", text.encode()))
    assert page.root.one("pre").raw_text == (
        "\n\tReplace\\u200b A\\x07\nwith\\u3164B\\ \\U000e0041 now\\rx"
    )
    assert "The text has 5 invisible characters. They are shown here as codes" in page.text
    one = give(web, "a\u200bb")
    assert "The text has 1 invisible character. It is shown" in one.text
    assert "invisible" not in give(web, "plain\ttext").text


@pytest.mark.parametrize("pasted", [False, True])
def test_ac5_3_the_stored_text_is_sent(ready, pasted):
    web = ready(ECR_001)
    text = "\ufeff".join(["", "  Replace\u200b A\r\n<b>with</b> {{ B }} \u00e9 \t\r\n\r\n"])
    page = give(web, text[1:]) if pasted else give(web, file=("a.md", text.encode()))
    form = page.form("Send")
    assert not list(form.all("input", "textarea", "select"))  # nothing that could be changed
    changed = web.browser.post(form.attributes["action"], {"text": "other text"})
    assert changed.status == 400 and not web.sent()
    web.browser.submit(page, "Send")
    sent = text[1:].replace("\r\n", "\n") if pasted else text[1:]
    assert web.client.texts == [sent]


def test_ac5_4_simultaneous_submissions(ready, prepare, short_wait):
    web = ready(client=HeldClient(ECR_001))
    page = prepare(web, TEXT)
    outcomes = []
    barrier = threading.Barrier(8)

    def submit():
        barrier.wait()
        outcomes.append(web.browser.submit(page, "Send").path)

    threads = [threading.Thread(target=submit) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(set(outcomes)) == 1 and outcomes[0].startswith("/jobs/")
    working = web.browser.get(outcomes[0])
    web.client.release.set()
    result = wait_for_outcome(web, working)
    assert result.heading == "Draft impact assessment"
    assert web.browser.submit(page, "Send").path == result.path
    assert web.client.texts == [TEXT.replace("\r\n", "\n")]

    back = web.browser.get(page.path)  # the Back button
    assert back.heading == "Already sent" and not back.has_button("Send")
    assert web.browser.get(back.link("Go to the outcome")).path == result.path


def test_ac5_5_do_not_send(ready, prepare):
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    reference = page.path.split("/")[2]
    after = web.browser.submit(page, "Do not send")
    assert after.path == "/"
    assert web.workspace.find_preparation(reference) is None
    late = web.browser.submit(page, "Send")
    assert late.status == 404 and "Nothing was sent." in late.text
    assert not web.sent()
    assert web.browser.submit(page, "Do not send").path == "/"


def test_ac5_5_too_late_to_refuse(ready, prepare):
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    web.browser.submit(page, "Send")
    assert web.browser.submit(page, "Do not send").heading == "Already sent"


def test_ac5_6_another_call_is_running(ready, prepare, short_wait):
    web = ready(client=HeldClient(ECR_001, ECR_002))
    first, second = prepare(web, TEXT), prepare(web, request_text("ECR-002"))
    running = web.browser.submit(first, "Send")
    refused = web.browser.submit(second, "Send")
    assert refused.path == second.path
    assert "Nothing was sent, because another AI call was running." in refused.text
    assert len(web.sent()) == 1
    web.client.release.set()
    wait_for_outcome(web, running)
    assert web.browser.get(second.path).has_button("Send")
    done = web.browser.submit(refused, "Send")
    done = done if done.path.startswith("/results/") else wait_for_outcome(web, done)
    assert done.heading == "Draft impact assessment (incomplete)"
    assert len(web.sent()) == 2


def test_ac5_7_the_import_changed(ready, prepare, import_sample):
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    import_sample(web, version=2)
    renewed = web.browser.submit(page, "Send")
    assert renewed.path.startswith("/send/") and renewed.path != page.path
    assert "import 1 was in use before, and now it is import 2" in renewed.text
    assert "checked against import 2" in renewed.text
    assert not web.sent()
    assert web.browser.submit(page, "Send").path == renewed.path
    assert "Made with import 2" in web.browser.submit(renewed, "Send").text
    assert len(web.sent()) == 1


def test_ac5_7_the_database_was_replaced(ready, prepare, replace_database):
    """The new import has the same number, so the number alone does not tell them apart."""
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    replace_database(web)
    renewed = web.browser.submit(page, "Send")
    assert renewed.path.startswith("/send/") and renewed.path != page.path
    assert "Nothing was sent, because the database was replaced" in renewed.text
    assert "has another import 1" in renewed.text
    assert not web.sent()
    assert web.browser.submit(renewed, "Send").heading == "Draft impact assessment"
    assert len(web.sent()) == 1


def test_ac5_7_the_import_is_gone(ready, prepare):
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    web.database.unlink()
    failed = web.browser.submit(page, "Send")
    assert failed.status == 503
    assert "There is no import yet. Import data first. Nothing was sent." in failed.text
    assert not web.sent()


def test_ac5_8_a_restarted_server(ready, start_app, prepare):
    web = ready(ECR_001)
    page = prepare(web, TEXT)
    restarted = start_app(client=FakeClient(ECR_001), database=web.database)
    after = restarted.browser.submit(page, "Send")
    assert after.status == 404
    assert "Nothing was sent." in after.text and "start again" in after.text
    assert not restarted.sent() and not web.sent()


def test_old_texts_are_forgotten(ready, prepare, monkeypatch):
    monkeypatch.setattr("change_impact.web.workspace.MAX_REMEMBERED", 2)
    web = ready(ECR_001)
    pages = [prepare(web, TEXT) for _ in range(3)]
    assert web.browser.get(pages[0].path).status == 404
    assert web.browser.get(pages[1].path).status == 200
