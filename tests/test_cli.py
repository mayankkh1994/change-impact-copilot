"""Command line options and usage errors (AC9.1)."""

import subprocess
import sys

import pytest

from change_impact.cli import main

FILES = ["--parts", "p.csv", "--bom", "b.csv", "--documents", "d.csv"]


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["unknown"],
        ["import"],
        ["import", *FILES[2:]],
        ["import", *FILES[:2], *FILES[4:]],
        ["import", *FILES[:4]],
        ["import", *FILES, "--force"],
        ["import", *FILES, "--db"],
        ["import", "--part", "p.csv", *FILES[2:]],
        ["imports", "--parts", "p.csv"],
    ],
)
def test_ac9_1_missing_or_unknown_option_shows_usage(arguments, capsys):
    with pytest.raises(SystemExit) as stopped:
        main(arguments)
    assert stopped.value.code == 2
    assert "usage: python -m change_impact" in capsys.readouterr().err


@pytest.mark.parametrize(
    "arguments",
    [["import", *FILES], ["imports"], ["impact", "--revise", "A"], ["impact"]],
    ids=["import", "imports", "impact", "impact without a change"],
)
def test_unknown_words_show_the_usage_of_the_command(arguments, capsys):
    """001 AC9.1 and 002 AC8.3, with the unknown words escaped and cut like other input."""
    with pytest.raises(SystemExit) as stopped:
        main([*arguments, "--force", "extra\x1b[2J", "--" + "x" * 5000])
    assert stopped.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith(f"usage: python -m change_impact {arguments[0]} [-h]")
    message = captured.err.splitlines()[-1]
    assert '"--force", "extra\\x1b[2J", "--xxx' in message
    assert "x" * 48 in message
    assert "x" * 49 not in captured.err
    assert all(character.isprintable() or character == "\n" for character in captured.err)


def test_ac9_1_module_runs_as_a_command():
    result = subprocess.run(
        [sys.executable, "-m", "change_impact", "import"], capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "usage: python -m change_impact import" in result.stderr
    assert "--documents" in result.stderr
