"""The live check script with a fake client (AC10.2). These tests never use the real API."""

import copy

import live_check
import pytest
from sample_answers import ECR_001, ECR_002, ECR_003, FakeClient, answer, request_text
from test_read_command import Terminal

from change_impact.model_client import ModelError


@pytest.fixture
def check(monkeypatch, capsys):
    def run(*answers, terminal=None):
        monkeypatch.setattr("sys.stdin", terminal or Terminal("yes\n"))
        client = FakeClient(*answers)
        code = live_check.main(client)
        captured = capsys.readouterr()
        return code, captured.out, captured.err, client.texts

    return run


def test_ac10_2_everything_as_expected(check):
    code, out, err, texts = check(ECR_001, ECR_002, ECR_003)
    assert code == 0
    assert texts == [request_text(name) for name in live_check.REQUESTS]
    assert "of the 3 files" in err
    assert "usually about $0.15, at most about $2.50" in err
    assert out.count("as expected") == 3
    assert "All requests: Tokens used: 7,500 input, 6,000 output. Estimated cost: $0.150." in out
    assert "Type y or yes" in err


def test_ac10_2_every_difference_is_printed(check):
    changed = copy.deepcopy(ECR_001) | {"reason": answer()["reason"]}
    error = ModelError("timeout", "No answer in time.")
    code, out, _, texts = check(changed, answer(), error)
    assert (code, len(texts)) == (1, 3)
    assert '  missing_information: expected [], found ["reason"]\n' in out
    assert "ECR-002: DIFFERENT\n  missing_information: expected" in out
    assert "ECR-003: DIFFERENT\n  not read: No answer in time.\n  Tokens used: not known" in out
    assert "All requests: Tokens used: 5,000 input" in out


@pytest.mark.parametrize("reply", ["y\n", "Y\n", "YES\n"])
def test_ac5_2_agreement_in_upper_or_lower_case(check, reply):
    code, _, _, texts = check(ECR_001, ECR_002, ECR_003, terminal=Terminal(reply))
    assert (code, len(texts)) == (0, 3)


@pytest.mark.parametrize(
    ("terminal", "expected"),
    [
        (Terminal("no\n"), 1),
        (Terminal("yes\n", is_terminal=False), 1),
        (Terminal(KeyboardInterrupt()), 130),
    ],
)
def test_ac10_2_nothing_is_sent_without_agreement(check, terminal, expected):
    code, out, err, texts = check(terminal=terminal)
    assert (code, out, texts) == (expected, "", [])
    assert "Nothing was sent" in err


def test_ac10_2_interrupted_while_sending(check):
    code, _, err, _ = check(ECR_001, KeyboardInterrupt())
    assert code == 130
    assert "may already have been sent" in err


def test_ac10_2_no_key(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    assert live_check.main() == 1
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_compare_finds_missing_and_extra_fields():
    assert live_check.compare({"a": 1, "b": 2}, {"b": 2, "c": 3}) == [
        "a: expected 1, found null",
        "c: expected null, found 3",
    ]
