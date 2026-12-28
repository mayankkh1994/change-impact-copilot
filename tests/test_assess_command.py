"""The assess command (AC1.6, AC1.7, R7, R9, R10), without the network."""

import io
import json
import logging
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx2
import pytest
from conftest import SAMPLE_DATA, link, part
from markdown_view import entries
from sample_answers import (
    ECR_001,
    SAMPLE_ANSWERS,
    SUMMARY_USAGE,
    USAGE,
    WORDED,
    FakeClient,
    request_text,
)
from test_read_command import KEY, QUESTION, REQUESTS, Terminal

import change_impact.anthropic_client as client_module
import change_impact.assessment_file as file_module
from change_impact.cli import main
from change_impact.model_client import ModelError

CHANGE = ["--replace", "WB-4201", "WB-4202", "--in", "AS-1100"]
OUTPUT = Path("draft.md")
WORDED_4 = "The proposal is to [F1]. This reaches [F2], among them the [F3], and [F4]."


@pytest.fixture
def model(monkeypatch):
    """Replace the real client."""
    fake = FakeClient()
    monkeypatch.setattr(client_module, "AnthropicClient", lambda key: fake)
    return fake


@pytest.fixture
def assess(run, run_import, sample, model, monkeypatch):
    """Import the sample data and return a function that runs the command, without a key."""
    assert run_import(sample).code == 0

    def run_assess(*options, answers=(), terminal=None):
        model.answers = list(answers)
        monkeypatch.setattr("sys.stdin", terminal or Terminal(is_terminal=False))
        return run("assess", *options)

    return run_assess


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)


class Replies(Terminal):
    """A terminal with one reply for each question."""

    def __init__(self, *replies):
        super().__init__()
        self.replies = list(replies)

    def readline(self):
        self.reply = self.replies.pop(0)
        return super().readline()


def request(name):
    return ["--request", REQUESTS / f"{name}.md"]


def test_ac1_7_and_ac10_1_part_numbers_without_a_key(assess, model, monkeypatch):
    def fail():
        raise AssertionError("no key may be looked for")

    monkeypatch.setattr("change_impact.cli.find_api_key", fail)
    result = assess(*CHANGE)
    assert (result.code, result.err) == (0, "")
    assert result.out.startswith("# Draft impact assessment\n")
    assert entries(result.out, "Document") == [f"DOC-00{number}" for number in range(1, 9)]
    assert model.texts == model.facts == []


def test_ac1_7_the_sdk_is_not_even_loaded(assess):
    code = "import sys; from change_impact.cli import main; main(sys.argv[1:]); "
    code += "assert 'anthropic' not in sys.modules"
    result = subprocess.run([sys.executable, "-c", code, "assess", *CHANGE], capture_output=True)
    assert (result.returncode, result.stderr) == (0, b"")


def test_ac1_6_two_processes_give_the_same_bytes(assess):
    changes = [*CHANGE, "--revise", "PK-6001", "--replace", "MC-4001", "MC-4002"]
    outputs = []
    for seed in ("1", "2"):
        command = [sys.executable, "-m", "change_impact", "assess", *changes]
        environment = os.environ | {"PYTHONHASHSEED": seed}
        printed = subprocess.run(command, capture_output=True, env=environment)
        command += ["--output", f"{seed}.md"]
        saved = subprocess.run(command, capture_output=True, env=environment)
        assert (printed.returncode, saved.returncode, saved.stderr) == (0, 0, b"")
        outputs.append((printed.stdout, Path(f"{seed}.md").read_bytes()))
    assert outputs[0] == outputs[1]
    assert outputs[0][0].splitlines() == outputs[0][1].splitlines()


def test_ac1_6_the_same_reading_gives_the_same_bytes(assess, key):
    texts = [
        assess(*request("ECR-002"), "--yes", answers=[SAMPLE_ANSWERS["ECR-002"]]).out
        for _ in range(2)
    ]
    assert texts[0] == texts[1]


def test_ac9_1_saving(assess):
    result = assess(*CHANGE, "--output", OUTPUT)
    assert (result.code, result.err) == (0, "")
    assert result.out == "Saved the draft assessment as draft.md.\n"
    content = OUTPUT.read_bytes()
    assert content.startswith(b"# Draft")
    assert b"\r" not in content
    assert content.decode() == assess(*CHANGE).out


@pytest.fixture
def run_process(run_import, make_files):
    """Run a command in a real process whose standard output is a pipe with Windows-1252."""
    description = "Sensor 125\u00b0C 10\u00b5F 4\u03a9 \u4e2d"
    parts = [part("TOP", description=description), part("LOW")]
    files = make_files(parts=parts, bom=[link("TOP", "LOW")], documents=[])
    assert run_import(files).code == 0

    def run_command(*options, **settings):
        command = [sys.executable, "-m", "change_impact", *options]
        environment = os.environ | {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"} | settings
        return subprocess.run(command, capture_output=True, env=environment)

    run_command.description = description
    return run_command


def test_ac9_1_redirected_output_has_the_bytes_of_the_file(run_process):
    options = ["assess", "--revise", "LOW"]
    assert run_process(*options, "--output", OUTPUT).returncode == 0
    printed = run_process(*options)
    assert (printed.returncode, printed.stderr) == (0, b"")
    assert f"`{run_process.description}`".encode() in printed.stdout
    assert printed.stdout == OUTPUT.read_bytes()

    long_name = "x" * 300 + ".md"  # it passes the check, but the system refuses it
    failed = run_process(*options, "--output", long_name)
    assert failed.returncode == 1
    assert b"could not be written" in failed.stderr
    assert failed.stdout == printed.stdout


def test_output_to_a_terminal_keeps_its_encoding(run_process, run, monkeypatch):
    class Window(io.TextIOWrapper):
        def isatty(self):
            return True

    window = Window(io.BytesIO(), encoding="cp1252", newline="\r\n")
    monkeypatch.setattr("sys.stdout", window)
    assert run("assess", "--revise", "LOW").code == 0
    shown = window.buffer.getvalue()
    assert "`Sensor 125\u00b0C 10\u00b5F 4\\u03a9 \\u4e2d`\r\n".encode("cp1252") in shown
    assert shown.count(b"\n") == shown.count(b"\r\n")


def test_ac11_3_the_output_of_other_commands_stays_as_it_was(run_process):
    printed = run_process("impact", "--revise", "LOW").stdout
    assert "Sensor 125\u00b0C 10\u00b5F 4\\u03a9".encode("cp1252") in printed
    assert printed.count(os.linesep.encode()) == printed.count(b"\n")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("HTTPS_PROXY", "socks5://user:hidden-word@127.0.0.1:9"),
        ("HTTPS_PROXY", "ftp://user:hidden-word@127.0.0.1:9"),
        ("SSL_CERT_FILE", "missing.pem"),
        # These names fail before they are looked up, so no network is used.
        ("HTTPS_PROXY", "http://user:hidden-word@proxy..invalid:9"),
        ("HTTPS_PROXY", "http://user:hidden-word@.proxy.invalid:9"),
        ("HTTPS_PROXY", f"http://user:hidden-word@{'x' * 64}.invalid:9"),
    ],
)
def test_ac7_6_a_connection_that_cannot_be_set_up(run_process, name, value):
    settings = {name: value, "ANTHROPIC_API_KEY": KEY}
    options = ["assess", "--revise", "LOW"]
    file = REQUESTS / "ECR-001.md"
    # At the same time, because each process with the AI needs seconds to load the SDK.
    with ThreadPoolExecutor() as pool:
        plain = pool.submit(run_process, *options)
        summary, *readings = [
            pool.submit(run_process, *command, "--yes", **settings)
            for command in (
                [*options, "--ai-summary"],
                ["read", file],
                ["assess", "--request", file],
            )
        ]
    result = summary.result()
    assert result.returncode == 0
    assert result.stdout == plain.result().stdout
    warning = result.stderr.decode().splitlines()[-1]
    assert warning.startswith("Warning: The connection to Anthropic's service")
    assert "nothing was sent" in warning
    assert "hidden-word" not in result.stderr.decode()

    for reading in readings:
        result = reading.result()
        assert (result.returncode, result.stdout) == (1, b"")
        error = result.stderr.decode().splitlines()[-1]
        assert error.startswith("Error: The connection to Anthropic's service")
        assert "could not be set up, so nothing was sent" in error
        assert "HTTPS_PROXY" in error
        assert "hidden-word" not in result.stderr.decode()


@pytest.mark.parametrize(
    "path", ["edited.md", ".", "missing/x.md", "NUL", "nul.md", "a:b", "change_impact.db"]
)
def test_ac9_2_to_ac9_4_a_wrong_path_is_found_first(assess, model, path):
    Path("edited.md").write_text("my edits")
    before = sorted(os.listdir())
    terminal = Terminal("y\n")
    # There is no key and no such request file, but the output path comes first.
    for options in (CHANGE, ["--request", "missing.md", "--ai-summary", "--yes"]):
        result = assess(*options, "--output", path, terminal=terminal)
        assert (result.code, result.out) == (1, "")
        assert result.err.startswith("Error: The ")
        assert path in result.err
    assert not terminal.was_asked
    assert model.texts == []
    assert sorted(os.listdir()) == before
    assert Path("edited.md").read_text() == "my edits"


def test_ac9_2_a_file_that_appears_during_the_run(assess, key, model, monkeypatch):
    def read(text):
        OUTPUT.write_text("my edits")
        return FakeClient(ECR_001).read(text)

    monkeypatch.setattr(model, "read", read)
    result = assess(*request("ECR-001"), "--yes", "--output", OUTPUT)
    assert result.code == 1
    assert "already exists" in result.err
    assert "Choose another name" in result.err
    assert OUTPUT.read_text() == "my edits"
    assert result.out.startswith("# Draft")  # the paid result is not lost


def test_ac9_5_a_failed_write(assess, monkeypatch):
    class Full:
        def __init__(self, *arguments):
            self.file = open(*arguments)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.file.close()

        def write(self, content):
            self.file.write(content[:5])
            raise OSError(28, "No space")

    monkeypatch.setattr(file_module, "open", Full, raising=False)
    result = assess(*CHANGE, "--output", OUTPUT)
    assert result.code == 1
    assert "draft.md could not be written (OSError). The assessment is written to" in result.err
    assert result.out.startswith("# Draft")
    assert result.out.endswith("\nEnd of the draft assessment\n")
    assert not OUTPUT.exists()


@pytest.mark.parametrize("name", SAMPLE_ANSWERS)
def test_ac1_2_and_ac10_1_written_requests(assess, key, model, name):
    result = assess(*request(name), "--yes", answers=[SAMPLE_ANSWERS[name]])
    expected = json.loads((SAMPLE_DATA / "expected" / f"{name}.json").read_text("utf-8"))
    assert result.code == 0  # with or without open questions
    assert model.texts == [request_text(name)]
    assert sorted(entries(result.out, "Document")) == expected["affected_documents"]
    assert f"- Source: the change request `{name}.md`, read by an AI\n" in result.out
    assert str(REQUESTS) not in result.out


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ([], "give either --request, or"),
        (["--output", "x.md"], "give either --request, or"),
        ([*CHANGE, "--request", "x.md"], "give either --request, or"),
        ([*CHANGE, "--request", ""], "give either --request, or"),
        ([*CHANGE, "--force"], "--force"),
        ([*CHANGE, "--ai"], "--ai"),
        (["--in", "A"], "must follow the change"),
        (["--request"], "--request"),
        ([*CHANGE, "x.md"], "x.md"),
    ],
)
def test_ac10_2_wrong_options_show_usage(options, message, capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["assess", *options])
    assert stopped.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("usage: python -m change_impact assess [-h]")
    assert message in captured.err.splitlines()[-1]


@pytest.mark.parametrize(
    "changes",
    [
        ["--revise", "NO-1", "--remove", "FG-1001"],
        ["--add", "SB-3001"],
        ["--revise", "NO-1\n# x"],
        [word for number in range(21) for word in ("--revise", f"P{number}")],
    ],
)
def test_ac10_3_the_errors_of_the_impact_command(assess, run, changes):
    result = assess(*changes, "--output", OUTPUT)
    expected = run("impact", *changes)
    assert expected.code == 1
    assert (result.code, result.out, result.err) == (1, "", expected.err)
    assert not OUTPUT.exists()


def test_ac10_3_no_usable_import(run, tmp_path):
    for options in ([], ["--db", tmp_path]):
        result = run("assess", *CHANGE, *options)
        assert (result.code, result.out) == (1, "")
        assert result.err == run("impact", *CHANGE, *options).err


def test_ac10_4_the_same_as_the_read_command(assess, key, run, model):
    file = REQUESTS / "ECR-001.md"
    failure = [ModelError("cut_off", "It was cut off.", USAGE, "req_9")]
    result = assess(*request("ECR-001"), "--yes", answers=failure)
    model.answers = failure
    expected = run("read", file, "--yes")
    assert (result.code, result.out, result.err) == (1, "", expected.err)
    assert "Request ID: req_9" in result.err

    result = assess(*request("ECR-001"), terminal=Terminal("n\n"))
    assert (result.code, result.out) == (1, "")
    assert result.err.endswith("Nothing was sent.\n")
    assert QUESTION in result.err

    result = assess("--request", "missing.md", "--yes")
    assert result.err == run("read", "missing.md", "--yes").err


def test_ac10_5_no_key(assess, model, run):
    terminal = Terminal("y\n")
    result = assess(*request("ECR-001"), terminal=terminal)
    assert (result.code, result.out) == (1, "")
    assert result.err == run("read", REQUESTS / "ECR-001.md").err
    assert "without --ai-summary" not in result.err
    result = assess(*CHANGE, "--ai-summary", terminal=terminal)
    assert (result.code, result.out) == (1, "")
    assert "ANTHROPIC_API_KEY" in result.err
    assert "The assessment also works without --ai-summary." in result.err
    assert not terminal.was_asked
    assert model.texts == model.facts == []


def test_ac10_5_no_terminal(assess, key, model):
    for terminal in (Terminal("yes\n", is_terminal=False), Terminal("")):
        result = assess(*request("ECR-001"), terminal=terminal)
        assert (result.code, result.out) == (1, "")
        assert "Use --yes" in result.err
        result = assess(*CHANGE, "--ai-summary", terminal=terminal)
        assert (result.code, result.out) == (1, "")
        assert "Use --yes" in result.err
        assert "The assessment also works without --ai-summary." in result.err
    assert model.texts == model.facts == []


@pytest.mark.parametrize("terminal", [None, Terminal("Y\n")])
def test_ac7_1_and_ac7_2_the_paragraph(assess, key, model, terminal):
    options = [] if terminal else ["--yes"]
    result = assess(*CHANGE, "--ai-summary", *options, answers=[WORDED], terminal=terminal)
    assert result.code == 0
    for fact in model.facts[0].splitlines():
        assert f"\n  {fact}\n" in f"\n{result.err}"
    assert "product data: part numbers and counts" in result.err
    assert (QUESTION in result.err) == (terminal is not None)
    assert result.err.endswith(f"{SUMMARY_USAGE}\n")  # AC7.8
    added = result.out.splitlines()
    for line in assess(*CHANGE).out.splitlines():
        added.remove(line)
    paragraph, label = [line for line in added if line]
    assert paragraph.startswith("AI wording: The proposal is to **replace `WB-4201`")
    assert label.startswith("An AI worded the paragraph above.")


def test_ac7_4_nothing_to_word(assess, key, model):
    options = [*request("ECR-002"), "--yes"]
    result = assess(*options, "--ai-summary", answers=[SAMPLE_ANSWERS["ECR-002"]])
    assert result.code == 0
    assert "Note: no facts were sent for the AI paragraph, because" in result.err
    assert model.facts == []
    assert result.out == assess(*options, answers=[SAMPLE_ANSWERS["ECR-002"]]).out


def test_ac7_5_a_refusal_still_gives_the_assessment(assess, key, model):
    result = assess(*CHANGE, "--ai-summary", "--output", OUTPUT, terminal=Terminal("n\n"))
    assert result.code == 0
    assert "The facts were not sent. The assessment is complete without" in result.err
    assert model.facts == []
    assert OUTPUT.read_bytes().decode() == assess(*CHANGE).out


@pytest.mark.parametrize(
    ("value", "words", "usage"),
    [
        (ModelError("timeout", "No answer in time."), "No answer in time.", False),
        (ModelError("unusable", "Unusable.", SUMMARY_USAGE, "req_9"), "Request ID: req_9", True),
        (f"{WORDED} It is approved.", "The AI's wording was discarded", True),
    ],
)
def test_ac7_6_and_ac7_8_a_failure_still_gives_the_assessment(assess, key, value, words, usage):
    result = assess(*CHANGE, "--ai-summary", "--yes", answers=[value])
    assert result.code == 0
    warning = result.err.splitlines()[-1]
    assert warning.startswith("Warning: ")
    assert words in warning
    assert warning.endswith("The assessment is complete without the AI paragraph.")
    assert (str(SUMMARY_USAGE) in result.err) == usage
    assert result.out == assess(*CHANGE).out


def test_ac7_7_two_calls_have_two_questions(assess, key, model):
    options = [*request("ECR-001"), "--ai-summary"]
    result = assess(*options, answers=[ECR_001, WORDED_4], terminal=Replies("y\n", "y\n"))
    assert result.code == 0
    places = [
        match.start()
        for words in ("The complete text", QUESTION, "These facts will be sent", QUESTION)
        for match in re.finditer(re.escape(words), result.err)
    ]
    first, asked, asked_again, second, *_ = places
    assert first < asked < result.err.index(str(USAGE)) < second < asked_again
    assert (len(model.texts), len(model.facts)) == (1, 1)
    assert "AI wording: " in result.out

    for reply in ("n\n", ""):  # no reply at all: the text was sent, so the result is delivered
        result = assess(*options, answers=[ECR_001], terminal=Replies("y\n", reply))
        assert result.code == 0
        assert "The facts were not sent." in result.err
        assert result.out.startswith("# Draft")


def test_ac10_6_ctrl_c(assess, key, model, monkeypatch):
    stop = KeyboardInterrupt()
    options = [*request("ECR-001"), "--ai-summary", "--output", OUTPUT]
    result = assess(*options, terminal=Terminal(stop))
    assert (result.code, result.out) == (130, "")
    assert result.err.endswith("Cancelled. Nothing was sent.\n")
    text = "Cancelled. The text may already have been sent to Anthropic and charged.\n"
    result = assess(*options, "--yes", answers=[stop])
    assert (result.code, result.err.endswith(text)) == (130, True)
    result = assess(*options, answers=[ECR_001], terminal=Replies("y\n", stop))
    assert (result.code, result.err.endswith(text)) == (130, True)
    result = assess(*options, "--yes", answers=[ECR_001, stop])
    assert result.code == 130
    assert "The text and the facts may already have been sent" in result.err
    assert not OUTPUT.exists()

    def interrupt(*_):
        raise KeyboardInterrupt("The incomplete file x could not be removed; delete it.")

    monkeypatch.setattr("change_impact.cli.save_new_file", interrupt)
    result = assess(*CHANGE, "--output", OUTPUT)
    assert result.code == 130
    assert result.err == (
        "Cancelled. Nothing was sent. The incomplete file x could not be removed; delete it.\n"
    )


def test_ac10_7_an_unexpected_problem(assess, monkeypatch):
    def fail(*_):
        raise RuntimeError("internal detail")

    monkeypatch.setattr("change_impact.cli.describe_assessment", fail)
    result = assess(*CHANGE, "--output", OUTPUT)
    assert (result.code, result.out) == (1, "")
    assert result.err == "Error: Unexpected problem (RuntimeError).\n"
    assert not OUTPUT.exists()


def test_the_database_does_not_change(assess):
    before = Path("change_impact.db").read_bytes()
    assert assess(*CHANGE).code == 0
    assert Path("change_impact.db").read_bytes() == before
    assert os.listdir() == ["change_impact.db"]


def test_ac7_3_the_whole_way_through_the_sdk(run, run_import, sample, key, monkeypatch, caplog):
    """The real client and the real SDK for both calls, with only the transport replaced."""
    caplog.set_level(logging.DEBUG)
    requests = []
    texts = [json.dumps(ECR_001), json.dumps({"text": WORDED_4})]

    def reply(sent):
        requests.append(sent)
        content = [{"type": "text", "text": texts.pop(0)}]
        body = {"type": "message", "content": content, "stop_reason": "end_turn"}
        body["usage"] = {"input_tokens": 1000, "output_tokens": 800}
        return httpx2.Response(200, json=body)

    real = client_module.AnthropicClient
    transport = httpx2.MockTransport(reply)
    monkeypatch.setattr(client_module, "AnthropicClient", lambda value: real(value, transport))
    run_import(sample)
    options = [*request("ECR-001"), "--ai-summary", "--yes", "--output", OUTPUT]
    result = run("assess", *options)
    assert result.code == 0
    assert "AI wording: " in OUTPUT.read_text("utf-8")
    sent = requests[1].content.decode() + str(requests[1].headers.raw)
    assert "FG-1001, FG-1002" in sent
    # A description, title, path, quote, file name and output name.
    for private in (
        "Bond wire",
        'drawing"',
        "AS-1100 > ",
        "Reduce material",
        "ECR-001",
        "draft.md",
    ):
        assert private not in sent
    assert '"tools"' not in sent
    for secret in (KEY, "WB-4201", "draft.md", "proposal"):
        assert secret not in caplog.text
    assert KEY not in result.out + result.err
