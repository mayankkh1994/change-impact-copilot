"""The assessment is saved as a new file only (AC9.1 to AC9.3, AC9.5, AC10.6)."""

import os

import pytest

import change_impact.assessment_file as module
from change_impact.assessment_file import OutputFileError, check_output_path, save_new_file


def test_ac9_1_utf_8_without_mark_and_with_plain_line_ends(tmp_path):
    path = tmp_path / "draft.md"
    check_output_path(path)
    save_new_file(path, "a\u00e4\u4e2d\nb\n")
    assert path.read_bytes() == b"a\xc3\xa4\xe4\xb8\xad\nb\n"


def test_ac9_2_an_existing_path_is_never_changed(tmp_path, monkeypatch):
    file = tmp_path / "edited.md"
    file.write_text("my edits")
    for path in (file, tmp_path, f"{tmp_path}{os.sep}"):
        with pytest.raises(OutputFileError, match="already exists.*Choose another name"):
            check_output_path(path)
    with pytest.raises(OutputFileError, match="already exists.*Choose another name"):
        save_new_file(file, "new")  # it appeared during the run
    monkeypatch.setattr(module.os.path, "lexists", lambda _: False)  # it appears just now
    with pytest.raises(OutputFileError, match="already exists.*Choose another name"):
        save_new_file(file, "new")
    assert file.read_text() == "my edits"
    assert os.listdir(tmp_path) == ["edited.md"]


def test_ac9_2_a_broken_link_also_exists(tmp_path):
    link = tmp_path / "link.md"
    try:
        link.symlink_to(tmp_path / "missing.md")
    except OSError:
        pytest.skip("this account may not create symbolic links")
    with pytest.raises(OutputFileError, match="already exists"):
        check_output_path(link)
    with pytest.raises(OutputFileError):
        save_new_file(link, "new")
    assert not (tmp_path / "missing.md").exists()


def test_ac9_3_a_folder_that_does_not_exist(tmp_path):
    with pytest.raises(OutputFileError, match="folder of the output file .* does not exist"):
        check_output_path(tmp_path / "missing" / "x.md")
    with pytest.raises(OutputFileError, match="no file name"):
        check_output_path(f"{tmp_path / 'missing'}{os.sep}")
    with pytest.raises(OutputFileError, match="no file name"):
        check_output_path("")


@pytest.mark.parametrize(
    "name",
    [
        *(
            "NUL",
            "nul",
            "nul.md",
            "NUL .md",
            "con",
            "PRN.txt",
            "aux",
            "COM1",
            "com9.md",
            "LPT1.a.b",
        ),
        *("COM\u00b9", "CONIN$", "conout$", "NUL:", "nul "),
    ],
)
def test_ac9_3_reserved_names_on_every_system(tmp_path, name):
    for path in (name, tmp_path / name):
        with pytest.raises(OutputFileError, match="reserved by Windows"):
            check_output_path(path)


@pytest.mark.parametrize("name", ["x.md:stream", "a?.md", "a*.md", 'a".md', "x.", "x ", "a\tb.md"])
def test_ac9_3_names_that_do_not_work_everywhere(tmp_path, name):
    with pytest.raises(OutputFileError, match="does not work on every system"):
        check_output_path(tmp_path / name)
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize(
    "name", ["null.md", "console.md", "com10.md", "com.md", "my nul.md", ".md"]
)
def test_names_that_only_look_reserved(tmp_path, name):
    check_output_path(tmp_path / name)


class FullDisk:
    """An open file that fails after a part of the text."""

    def __init__(self, path, mode, problem):
        self.file = open(path, mode)
        self.problem = problem

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.file.close()

    def write(self, content):
        self.file.write(content[:3])
        raise self.problem


@pytest.fixture
def full_disk(monkeypatch):
    def fail(problem):
        monkeypatch.setattr(
            module, "open", lambda path, mode: FullDisk(path, mode, problem), raising=False
        )

    return fail


@pytest.mark.parametrize(
    ("problem", "expected"), [(OSError(28, "x"), OutputFileError), (KeyboardInterrupt(),) * 2]
)
def test_ac9_5_and_ac10_6_an_incomplete_file_is_removed(tmp_path, full_disk, problem, expected):
    expected = expected if isinstance(expected, type) else type(expected)
    full_disk(problem)
    with pytest.raises(expected) as failed:
        save_new_file(tmp_path / "x.md", "synthetic")
    assert os.listdir(tmp_path) == []
    assert "could not be removed" not in str(failed.value)


@pytest.mark.parametrize("problem", [OSError(28, "x"), KeyboardInterrupt()])
def test_ac9_5_a_file_that_cannot_be_removed_is_named(tmp_path, full_disk, monkeypatch, problem):
    def refuse(_):
        raise PermissionError

    full_disk(problem)
    monkeypatch.setattr(module.os, "unlink", refuse)
    with pytest.raises((OutputFileError, KeyboardInterrupt), match="x.md could not be removed"):
        save_new_file(tmp_path / "x.md", "synthetic")
