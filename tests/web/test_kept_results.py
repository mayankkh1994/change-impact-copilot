"""Results after a newer import, and how many are kept (AC10.4, AC10.5)."""

import pytest
from sample_answers import WORDED


def test_ac10_4_a_result_of_an_older_import(ready, check_wire, import_sample):
    web = ready(WORDED)
    page = check_wire(web)
    download = web.browser.client.get(page.link("Download the draft")).content
    sending = web.browser.submit(page, "Add a paragraph worded by AI")
    import_sample(web, version=2)

    shown = web.browser.get(page.path)
    message = "This result was made with import 1, but import 2 is now in use."
    assert message in shown.text and message not in page.text
    for name in ("changes", "questions", "points", "parts", "documents"):
        assert shown.section(name).raw_text == page.section(name).raw_text
    assert not shown.has_button("Add a paragraph worded by AI")
    assert web.browser.client.get(page.link("Download the draft")).content == download

    after = web.browser.submit(sending, "Send")
    assert after.path == page.path
    assert "Nothing was sent, because import 2 is now in use." in after.text
    assert not web.sent()
    # The form of a page that was opened before the newer import
    late = web.browser.submit(page, "Add a paragraph worded by AI")
    assert late.path == page.path and not web.sent()


def test_ac10_4_a_result_of_a_replaced_database(ready, check_wire, replace_database):
    web = ready(WORDED)
    page = check_wire(web)
    sending = web.browser.submit(page, "Add a paragraph worded by AI")
    replace_database(web)

    shown = web.browser.get(page.path)
    message = "The database was replaced after this result was made, and has another import 1."
    assert message in shown.text and message not in page.text
    assert not shown.has_button("Add a paragraph worded by AI")
    assert web.browser.submit(page, "Add a paragraph worded by AI").path == page.path
    after = web.browser.submit(sending, "Send")
    assert after.path == page.path
    assert "Nothing was sent, because the database was replaced, and has another" in after.text
    assert not web.sent()
    assert message not in check_wire(web).text  # a new result belongs to the new import


def test_ac10_5_only_the_ten_newest_results_are_kept(ready, check_wire):
    web = ready()
    pages = [check_wire(web) for _ in range(11)]
    for address in (pages[0].path, f"{pages[0].path}/download", f"{pages[0].path}/parts"):
        dropped = web.browser.get(address)
        assert dropped.status == 404
        assert "Only the 10 newest results are kept, until the server stops." in dropped.text
        assert dropped.link("Go to the start page") == "/"
    assert all(web.browser.get(page.path).status == 200 for page in pages[1:])
    assert "Only the 10 newest results are kept" in pages[1].text
    assert "Download this one to keep it" in pages[1].text
    listed = [
        link.attributes["href"]
        for link in web.browser.get("/").main.all("a")
        if link.attributes["href"].startswith("/results/")
    ]
    assert listed == [page.path for page in reversed(pages[1:])]


@pytest.mark.parametrize("dropped", [False, True])
def test_a_paid_paragraph_is_never_lost(ready, check_wire, dropped):
    """If its result was dropped during the call, it comes back."""
    web = ready(WORDED)
    page = check_wire(web)
    sending = web.browser.submit(page, "Add a paragraph worded by AI")
    if dropped:
        for _ in range(10):
            check_wire(web)
        assert web.browser.get(page.path).status == 404
    after = web.browser.submit(sending, "Send")
    assert after.path == page.path and "AI wording:" in after.text
    assert len(web.workspace.list_results()) == (10 if dropped else 1)
