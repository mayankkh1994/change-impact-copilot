"""The import of three uploaded files (R2, AC12.4)."""

import threading

import pytest
from conftest import BOM_HEADER, PARTS_HEADER, csv_text, link, part

from change_impact.storage import list_imports
from web.conftest import SAMPLE_FILES, wait_for_outcome


def import_files(web, **changed):
    start = web.browser.get("/")
    return web.browser.submit(start, "Import the three files", files=SAMPLE_FILES | changed)


def test_ac2_1_the_sample_files(start_app):
    web = start_app()
    page = import_files(web)
    assert page.heading == "Import 1 was saved"
    assert "15 parts, 16 BOM links and 11 documents" in page.text
    start = web.browser.get(page.link("Go to the start page to check a change"))
    assert "Product data in use: import 1" in start.text


def test_ac2_2_errors_are_those_of_the_command(ready, tmp_path, run_import, sample):
    web = ready()
    page = import_files(web, parts=("bom.csv", SAMPLE_FILES["bom"][1]))
    assert page.status == 422
    assert page.heading == "Nothing was imported"
    assert "Nothing was saved" in page.text and "Import 1 is still in use" in page.text

    sample.parts = sample.bom
    lines = run_import(sample).err.splitlines()
    expected = [line.partition(": ")[2] for line in lines[:-1]]
    entries = [entry.raw_text for entry in page.main.all("li")]
    shown = [entry.replace("\n", ": ", 1) for entry in entries]
    # The page shows the errors first, and starts each message with a capital letter.
    assert sorted(map(str.lower, shown)) == sorted(map(str.lower, expected))
    assert len(expected) > 5
    assert lines[-1] == "Nothing was saved. Total errors: " + page.text.split("errors: ")[1][0]


def test_ac2_2_the_first_100_errors(start_app):
    web = start_app()
    rows = [part(f"P{number}", kind="wrong") for number in range(150)]
    page = import_files(web, parts=("parts.csv", csv_text(PARTS_HEADER, rows).encode()))
    assert "There is still no import in use" in page.text
    total = len(list(page.main.all("li")))
    assert total == 100 + len(list(page.main.all("ul")))  # the notes, if there are any
    assert "Only the first 100 are shown" in page.text
    assert "parts file parts.csv, row 2, column type" in page.text


def test_ac2_2_warnings_and_notes_are_shown(start_app):
    web = start_app()
    warned = SAMPLE_FILES["parts"][1].replace(b"revision", b"revision,colour", 1)
    lines = warned.decode().splitlines()
    text = "\n".join([lines[0], *(line.replace(",", ",,", 1) for line in lines[1:])])
    text = text.replace("revision,colour", "colour,revision", 1)
    page = import_files(web, parts=("parts.csv", text.encode()))
    assert page.heading == "Import 1 was saved"
    assert 'The unknown column "colour" was ignored' in page.text
    noted = import_files(web, parts=("parts.csv", b"\xff"))
    assert "The check for unknown parts was skipped" in noted.text


@pytest.mark.parametrize(
    "missing", [["parts"], ["bom", "documents"], ["parts", "bom", "documents"]]
)
def test_ac2_3_files_that_were_not_chosen(start_app, missing):
    web = start_app()
    page = import_files(web, **dict.fromkeys(missing, ("", b"")))
    assert page.status == 422
    labels = {"parts": "parts file", "bom": "BOM file", "documents": "documents file"}
    for name, label in labels.items():
        assert (f"Choose the {label}." in page.text) == (name in missing)
    assert not web.database.exists()


def test_ac2_4_the_same_files_again(ready):
    page = import_files(ready())
    assert page.heading == "Already imported"
    assert "already loaded as import 1" in page.text


@pytest.mark.parametrize(
    ("sent", "shown"),
    [
        ("C:\\Users\\someone\\my parts.csv", "my parts.csv"),
        ("../../../etc/passwd", "passwd"),
        ("..\\..\\x.csv", "x.csv"),
        ("folder/", "file without a name"),
        ("..", ".."),
        ("a\0b.csv", r"a\x00b.csv"),
        ("NUL", "NUL"),
        ("a:b*?<x>.csv", "a:b*?<x>.csv"),
        ("Gr\u00f6\u00dfe\u202egpj.csv", "Größe\\u202egpj.csv"),
        ("x" * 300, "x" * 255),
    ],
)
def test_ac2_5_file_names(start_app, sent, shown):
    web = start_app()
    page = import_files(web, parts=(sent, SAMPLE_FILES["parts"][1]))
    assert page.heading == "Import 1 was saved"
    assert f"From {shown}, bom.csv and documents.csv" in web.browser.get("/").text
    failed = import_files(web, parts=(sent, b"x"))
    assert f"parts file {shown}" in failed.text


def test_ac2_5_the_name_is_never_a_path(ready, monkeypatch):
    web = ready()
    seen = []

    def look(*arguments, display_names):
        seen.append((arguments[:3], display_names))
        raise RuntimeError

    monkeypatch.setattr("change_impact.web.workspace.import_files", look)
    import_files(web, bom=("../secret-name.csv", b"x"))
    paths, names = seen[0]
    assert "secret-name" not in " ".join(map(str, paths))
    assert names[1] == "secret-name.csv"
    assert {path.parent for path in paths} == {web.workspace.upload_folder}


def test_ac12_4_no_files_are_left(ready, monkeypatch, short_wait):
    web = ready()
    folder = web.workspace.upload_folder
    assert folder.is_dir()
    for changed in ({}, {"bom": ("bad.csv", b"x")}):
        wait_for_outcome(web, import_files(web, **changed))
    assert not list(folder.iterdir())

    release = threading.Event()
    import change_impact.web.workspace as workspace

    original = workspace.import_files

    def wait(*arguments, **options):
        assert release.wait(20)
        return original(*arguments, **options)

    monkeypatch.setattr(workspace, "import_files", wait)
    pages = [import_files(web) for _ in range(6)]
    assert len(list(folder.iterdir())) == 18
    refused = import_files(web)
    assert refused.status == 503 and "5 other jobs are already waiting" in refused.text
    assert len(list(folder.iterdir())) == 18
    release.set()
    for page in pages:
        wait_for_outcome(web, page)
    assert not list(folder.iterdir())
    assert web.workspace.close() is None
    assert not folder.exists()


def test_ac12_4_a_folder_that_cannot_be_removed(start_app, monkeypatch):
    from change_impact.web.server import _describe_end

    web = start_app()
    with monkeypatch.context() as patch:
        patch.setattr("shutil.rmtree", lambda *_, **__: None)
        left = web.workspace.close()
    assert left == web.workspace.upload_folder
    assert str(left) in _describe_end(False, left)


def test_the_start_page_answers_while_an_import_saves(ready, monkeypatch, short_wait):
    """A large import locks the database, so the page shows what was in use before it."""
    import change_impact.web.workspace as workspace

    web = ready()
    saving, release = threading.Event(), threading.Event()
    original = workspace.import_files

    def lock(*arguments, **options):
        import sqlite3

        with sqlite3.connect(web.database, isolation_level=None) as connection:
            connection.execute("BEGIN EXCLUSIVE")
            saving.set()
            assert release.wait(20)
            connection.execute("ROLLBACK")
        connection.close()
        return original(*arguments, **options)

    monkeypatch.setattr(workspace, "import_files", lock)
    parts = csv_text(PARTS_HEADER, [part("A"), part("B")]).encode()
    page = import_files(
        web,
        parts=("parts.csv", parts),
        bom=("bom.csv", csv_text(BOM_HEADER, [link("A", "B")]).encode()),
        documents=("documents.csv", SAMPLE_FILES["documents"][1].splitlines()[0]),
    )
    assert saving.wait(20)
    start = web.browser.get("/")
    assert "Product data in use: import 1" in start.text
    assert "Import of three files" in start.text
    release.set()
    assert wait_for_outcome(web, page).heading == "Import 2 was saved"
    assert "Product data in use: import 2" in web.browser.get("/").text


def test_ac13_3_an_import_into_an_unusable_database(ready):
    web = ready()
    web.database.write_bytes(b"something else")
    page = web.browser.post("/import", files=SAMPLE_FILES)
    assert page.status == 503
    assert "is not a Change Impact Copilot database" in page.text


def test_two_tabs_import_one_after_the_other(start_app):
    web = start_app()
    outcomes = []
    changed = SAMPLE_FILES["parts"][1] + b"NEW-1,A,New part,component,,released\n"
    threads = [
        threading.Thread(
            target=lambda content=content: outcomes.append(import_files(web, **content))
        )
        for content in ({}, {"parts": ("other.csv", changed)})
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(page.heading for page in outcomes) == ["Import 1 was saved", "Import 2 was saved"]
    assert [item.number for item in list_imports(web.database)] == [2, 1]
