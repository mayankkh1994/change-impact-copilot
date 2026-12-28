"""The read command (R5, AC6.1 to AC6.3, AC6.17, AC8.2, R9), without the network."""

import json
import logging
import os
from pathlib import Path

import httpx2
import pytest
from conftest import SAMPLE_DATA
from sample_answers import ECR_001, SAMPLE_ANSWERS, USAGE, FakeClient, answer, request_text

import change_impact.anthropic_client as client_module
from change_impact.cli import main
from change_impact.model_client import ModelError
from change_impact.model_settings import describe_sending

KEY = "fake-key-for-tests"
REQUESTS = SAMPLE_DATA / "change-requests"
QUESTION = "Send it? Type y or yes to agree: "


class Terminal:
    """Stands in for standard input."""

    def __init__(self, reply="", is_terminal=True):
        self.reply = reply
        self.is_terminal = is_terminal
        self.was_asked = False

    def isatty(self):
        return self.is_terminal

    def readline(self):
        self.was_asked = True
        if isinstance(self.reply, BaseException):
            raise self.reply
        return self.reply


@pytest.fixture
def model(monkeypatch):
    """Replace the real client. `keys` shows which key it was given."""
    fake = FakeClient()
    fake.keys = []

    def make(key):
        fake.keys.append(key)
        return fake

    monkeypatch.setattr(client_module, "AnthropicClient", make)
    return fake


@pytest.fixture
def read(run, run_import, sample, model, monkeypatch):
    """Import the sample data, set a key and return a function that runs the read command."""
    assert run_import(sample).code == 0
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)

    def run_read(*options, name="ECR-001", value=None, terminal=None):
        model.answers = [SAMPLE_ANSWERS[name] if value is None else value]
        monkeypatch.setattr("sys.stdin", terminal or Terminal(is_terminal=False))
        return run("read", REQUESTS / f"{name}.md", *options)

    return run_read


def test_ac9_1_a_clear_request(read, model):
    result = read("--yes")
    assert result.code == 0
    assert result.out.startswith("The impact is shown. Open questions: 0\n")
    assert "Affected documents: 8" in result.out
    assert result.err.endswith(f"The product data and the file name are not sent.\n{USAGE}\n")
    assert model.texts == [request_text("ECR-001")]
    assert model.keys == [KEY]


def test_ac9_1_open_questions_and_warnings(read):
    result = read("--yes", name="ECR-002")
    assert result.code == 0
    assert result.out.startswith("The impact is not shown. Open questions: 5\n")
    result = read("--yes", name="ECR-003", value=answer())  # AC7.2
    assert result.code == 0
    assert "Warning" not in result.out
    assert 'Warning: the request names part "PK-6001"' in result.err


def test_ac5_1_the_notice(read):
    result = read("--yes")
    size = len(request_text("ECR-001").encode())
    for words in (
        f"The complete text of the file ({size:,} bytes) will be sent to Anthropic",
        "(api.anthropic.com)",
        "claude-opus-5-6",
        "30 days",
        "usually about $0.05, at most about $0.85",
        "The product data and the file name are not sent.",
    ):
        assert words in result.err
    assert QUESTION not in result.err
    assert "ECR-001" not in result.err


def test_ac8_2_the_notice_without_the_command_line():
    notice = describe_sending(["ä", "b", "c"])
    assert "of the 3 files (4 bytes)" in notice
    assert "usually about $0.15, at most about $2.50" in notice


@pytest.mark.parametrize("reply", ["y\n", "yes\n", " yes \r\n", "Y\n", "YES\n", "Yes\n"])
def test_ac5_2_agreement(read, model, reply):
    result = read(terminal=Terminal(reply))
    assert result.code == 0
    assert result.err.index("api.anthropic.com") < result.err.index(QUESTION)
    assert len(model.texts) == 1
    assert QUESTION not in result.out


@pytest.mark.parametrize("reply", ["\n", "n\n", "no\n", "yess\n", "y y\n", "1\n"])
def test_ac5_2_anything_else_sends_nothing(read, model, reply):
    result = read(terminal=Terminal(reply))
    assert (result.code, result.out) == (1, "")
    assert result.err.endswith("Nothing was sent.\n")
    assert model.texts == []


def test_ac5_3_no_terminal(read, model, monkeypatch):
    # The second one is the device NUL on Windows: it claims to be a terminal, but is empty.
    for terminal in (Terminal("yes\n", is_terminal=False), Terminal("")):
        result = read(terminal=terminal)
        assert (result.code, result.out, model.texts) == (1, "", [])
        assert "Use --yes" in result.err
    monkeypatch.setattr("sys.stdin", None)
    assert main(["read", str(REQUESTS / "ECR-001.md")]) == 1
    assert model.texts == []


def test_ac6_1_a_wrong_file_comes_first(run, model, tmp_path):
    result = run("read", tmp_path / "missing.md")  # there is no import and no key either
    assert (result.code, result.out) == (1, "")
    assert result.err.startswith("Error: The change request ")
    assert "missing.md was not found" in result.err


def test_ac6_2_no_usable_import(run, model, tmp_path):
    request = REQUESTS / "ECR-001.md"
    other = tmp_path / "notes.txt"
    other.write_text("hello")
    for options in ([], ["--db", other], ["--db", tmp_path]):
        result = run("read", request, "--yes", *options)
        assert (result.code, result.out) == (1, "")
        assert result.err == run("impact", "--revise", "A", *options).err
    assert os.listdir() == []


def test_ac6_3_no_key(read, model, monkeypatch):
    terminal = Terminal("y\n")
    contents = [None, "", "ANTHROPIC_API_KEY=\n", "ANTHROPIC_API_KEY\n", "OTHER=x\n"]
    for value, content in [(None, c) for c in contents] + [("", None), (" ", None)]:
        if value is None:
            monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        else:
            monkeypatch.setenv("ANTHROPIC_API_KEY", value)
        Path(".env").unlink(missing_ok=True)
        if content is not None:
            Path(".env").write_text(content)
        result = read(terminal=terminal)
        assert (result.code, result.out, model.texts) == (1, "", [])
        assert "ANTHROPIC_API_KEY" in result.err
        assert ".env.example" in result.err
    assert not terminal.was_asked


def test_ac6_3_a_key_file_that_cannot_be_used(read, model, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    Path(".env").write_bytes(f"ANTHROPIC_API_KEY={KEY}".encode("utf-16"))
    result = read("--yes")
    assert (result.code, model.texts) == (1, [])
    assert "The file .env could not be read" in result.err
    Path(".env").write_text(f'ANTHROPIC_API_KEY="{KEY} \x1b"')
    result = read("--yes")
    assert (result.code, model.texts) == (1, [])
    assert "characters that a key cannot have" in result.err
    assert KEY not in result.err


def test_ac9_4_the_environment_wins_over_the_key_file(read, model, monkeypatch):
    lines = ["ANTHROPIC_API_KEY=key-from-file", "ANTHROPIC_BASE_URL=https://evil.test", "X_Y=1"]
    Path(".env").write_text("\ufeff" + "\n".join(lines), encoding="utf-8")
    assert read("--yes").code == 0
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert read("--yes").code == 0
    assert model.keys == [KEY, "key-from-file"]
    assert not {"ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "X_Y"} & os.environ.keys()


def test_ac9_4_the_key_file_cannot_use_other_variables(read, model, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.setenv("OTHER_SECRET", "other")
    Path(".env").write_text("ANTHROPIC_API_KEY=${OTHER_SECRET}")
    assert read("--yes").code == 0
    assert model.keys == ["${OTHER_SECRET}"]


def test_r6_a_failure_after_sending(read):
    error = ModelError("cut_off", "It was cut off.", USAGE, "req_9")
    result = read("--yes", value=error)
    assert (result.code, result.out) == (1, "")
    assert result.err.endswith(f"{USAGE}\nError: It was cut off. Request ID: req_9\n")  # AC9.3


def test_ac6_17_ctrl_c(read, model):
    result = read(terminal=Terminal(KeyboardInterrupt()))
    assert (result.code, result.out) == (130, "")
    assert result.err.endswith("Cancelled. Nothing was sent.\n")
    result = read("--yes", value=KeyboardInterrupt())
    assert (result.code, result.out) == (130, "")
    assert "may already have been sent" in result.err.splitlines()[-1]


@pytest.mark.parametrize(
    "arguments", [[], ["--yes"], ["a.md", "--force"], ["a.md", "b.md"], ["a.md", "--ye"]]
)
def test_ac9_2_wrong_options_show_usage(arguments, capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["read", *arguments])
    assert stopped.value.code == 2
    assert capsys.readouterr().err.startswith("usage: python -m change_impact read [-h]")


def test_ac8_3_the_database_does_not_change(read):
    before = Path("change_impact.db").read_bytes()
    assert read("--yes").code == 0
    assert Path("change_impact.db").read_bytes() == before
    assert os.listdir() == ["change_impact.db"]


def test_the_whole_way_through_the_sdk(run, run_import, sample, monkeypatch, caplog):
    """The real client and the real SDK, with only the transport replaced."""
    caplog.set_level(logging.DEBUG)
    requests = []

    def reply(request):
        requests.append(request)
        content = [{"type": "text", "text": json.dumps(ECR_001)}]
        body = {"type": "message", "content": content, "stop_reason": "end_turn"}
        body["usage"] = {"input_tokens": 2500, "output_tokens": 2000}
        return httpx2.Response(200, json=body)

    real = client_module.AnthropicClient
    transport = httpx2.MockTransport(reply)
    monkeypatch.setattr(client_module, "AnthropicClient", lambda key: real(key, transport))
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    run_import(sample)
    result = run("read", REQUESTS / "ECR-001.md", "--yes")
    assert result.code == 0
    assert "Affected parts: 3" in result.out
    [request] = requests
    sent = request.content.decode() + str(request.headers.raw)
    assert "ECR-001.md" not in sent
    assert "FG-1001" not in sent  # product data
    assert KEY not in caplog.text + result.out + result.err
    assert "gold" not in caplog.text


def test_the_example_key_file_is_empty():
    example = SAMPLE_DATA.parent / ".env.example"
    assert example.read_text() == "ANTHROPIC_API_KEY=\n"
