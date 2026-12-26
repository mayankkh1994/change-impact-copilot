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


def test_ac9_1_module_runs_as_a_command():
    result = subprocess.run(
        [sys.executable, "-m", "change_impact", "import"], capture_output=True, text=True
    )
    assert result.returncode == 2
    assert "usage: python -m change_impact import" in result.stderr
    assert "--documents" in result.stderr
