"""The command itself, in its own process and over real HTTP (R1)."""

import http.client
import re
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time
from contextlib import ExitStack, closing, suppress
from pathlib import Path

import pytest
from conftest import PARTS_HEADER, csv_text, part
from sample_answers import request_text

from change_impact.cli import build_parser
from change_impact.storage import list_imports
from change_impact.web.request_checks import SECURITY_HEADERS
from web.browser import parse
from web.conftest import SAMPLE_FILES, WIRE
from web.server_process import run_server, serve

ROWS = {
    f"{name}-{number}": WIRE.get(f"{name}-{number}", "")
    for number in range(1, 21)
    for name in ("kind", "part", "replacement", "assembly")
}

# The real command, but with an AI call that does not end.
SLOW = """
import sys, time
import change_impact.web.server as server
from change_impact.cli import main

class Client:
    def read(self, text):
        print("called", file=sys.stderr, flush=True)
        time.sleep(300)

server.serve.__defaults__ = (lambda: "fake", lambda key: Client(), None)
sys.exit(main())
"""


@pytest.fixture
def start_server(tmp_path):
    def start(*command):
        return run_server(tmp_path, *command)

    start.temporary = tmp_path / "temporary"
    return start


def test_ac1_1_and_ac8_1_the_whole_path(start_server, tmp_path, run):
    database = tmp_path / "own.db"
    with start_server(*serve("--db", database)) as server:
        start = server.request("GET", "/")
        assert start.status == 200
        assert "There is no import yet" in parse(start.content.decode()).text
        sheet = server.request("GET", "/style.css")
        assert sheet.status == 200 and b"--accent" in sheet.content
        assert not database.exists()

        imported = server.send_form("/import", files=SAMPLE_FILES.items())
        page = server.request("GET", server.follow(imported))
        assert b"Import 1 was saved" in page.content
        result = server.follow(server.send_form("/changes", ROWS.items()))
        assert result.startswith("/results/")
        assert b"FG-1002" in server.request("GET", result).content
        download = server.request("GET", f"{result}/download").content
        assert len(list(start_server.temporary.iterdir())) == 1
        seconds, code, log = server.stop()
    assert (code, seconds < 5) == (130, True)
    assert "The server has stopped" in log and "may already have been sent" not in log
    assert not list(start_server.temporary.iterdir())  # AC12.4

    options = ("--replace", "WB-4201", "WB-4202", "--in", "AS-1100", "--db", database)
    saved = tmp_path / "draft.md"
    assert run("assess", *options, "--output", saved).code == 0
    assert download == saved.read_bytes()


def test_ac1_1_and_ac1_2_the_default_address():
    arguments = build_parser().parse_args(["serve"])
    assert (arguments.port, arguments.db) == (8000, "change_impact.db")
    with pytest.raises(SystemExit):
        build_parser().parse_args(["serve", "--host", "0.0.0.0"])  # noqa: S104


def test_ac1_2_only_this_computer_can_connect(monkeypatch):
    from change_impact.web import server

    monkeypatch.setenv("HOST", "0.0.0.0")  # noqa: S104
    monkeypatch.setenv("UVICORN_HOST", "0.0.0.0")  # noqa: S104
    with server.open_socket(0) as listener:
        assert listener.getsockname()[0] == "127.0.0.1"


@pytest.mark.parametrize("port", ["-1", "65536", "x", "", "8000.5", "\u0668"])
def test_ac1_2_wrong_ports(run, capsys, port):
    with pytest.raises(SystemExit) as stopped:
        run("serve", "--port", port)
    assert stopped.value.code == 2
    assert "from 0 to 65535" in capsys.readouterr().err


def test_ac1_3_a_port_in_use(run):
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        result = run("serve", "--port", other.getsockname()[1])
    assert (result.code, result.out) == (1, "")
    assert "cannot be used" in result.err and "--port" in result.err


@pytest.mark.skipif(sys.platform != "win32", reason="other systems never share a port")
def test_ac1_3_no_other_program_can_share_the_port():
    from change_impact.web.server import open_socket

    with open_socket(0) as listener, socket.socket() as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            other.bind(listener.getsockname())


def test_ac1_3_a_database_that_cannot_be_used(run):
    Path("other.db").write_text("something else")
    for path, message in (("other.db", "is not a Change Impact"), ("no/x.db", "does not exist")):
        result = run("serve", "--port", 0, "--db", path)
        assert (result.code, result.out) == (1, "")
        assert message in result.err


def test_ac1_4_stopped_during_an_ai_call(start_server, tmp_path):
    with start_server("-c", SLOW, *serve()[2:]) as server:
        server.follow(server.send_form("/import", files=SAMPLE_FILES.items()))
        text = request_text("ECR-001")
        prepared = server.send_form("/requests", [("text", text)], [("file", ("", b""))])
        sent = server.send_form(prepared.getheader("Location"))
        assert sent.getheader("Location").startswith("/jobs/")
        server.wait_for_log("called")
        seconds, code, log = server.stop()
    assert code == 130, log
    assert seconds < 5
    assert "may already have been sent to Anthropic" in log
    assert "Traceback" not in log
    assert not list(start_server.temporary.iterdir())


def test_ac1_4_stopped_during_an_import(start_server, tmp_path):
    rows = [part(f"P{number}", description="x" * 200) for number in range(100_000)]
    files = {
        "parts": ("parts.csv", csv_text(PARTS_HEADER, rows).encode()),
        "bom": ("bom.csv", b"parent_part,child_part,quantity,unit\nP0,P1,1,each\n"),
        "documents": ("documents.csv", b"document_id,title,type,revision,part_number\n"),
    }
    database = tmp_path / "change_impact.db"
    with start_server(*serve()) as server:
        assert server.send_form("/import", files=files.items()).status == 303
        end = time.monotonic() + 60
        # Stop in the middle of the save, if this computer is not too fast for it.
        while not database.exists() or database.stat().st_size < 1_000_000:
            assert time.monotonic() < end
            time.sleep(0.01)
        seconds, code, log = server.stop()
    assert (code, seconds < 5) == (130, True), log
    imports = list_imports(database)
    assert not imports or imports[0].counts.parts == 100_000


@pytest.mark.parametrize("work", ["start page", "check", "import", "100 pages"])
def test_ac1_4_stopped_while_the_database_is_locked(start_server, tmp_path, work):
    """Another program holds the lock. SQLite cannot be interrupted while it waits for it."""
    database = tmp_path / "change_impact.db"
    with start_server(*serve()) as server:
        imported = server.send_form("/import", files=SAMPLE_FILES.items())
        assert b"Import 1 was saved" in server.request("GET", server.follow(imported)).content
        content = SAMPLE_FILES["parts"][1] + b"NEW-1,A,New part,component,,released\n"
        changed = SAMPLE_FILES | {"parts": ("parts.csv", content)}

        def ask():
            with suppress(OSError, http.client.HTTPException):  # it can be cut off by the stop
                if "page" in work:
                    server.request("GET", "/")
                elif work == "check":
                    server.send_form("/changes", ROWS.items())
                else:
                    server.send_form("/import", files=changed.items())

        with closing(sqlite3.connect(database, isolation_level=None)) as other:
            other.execute("BEGIN EXCLUSIVE")
            count = 100 if work == "100 pages" else 1  # more than the threads that make pages
            clients = [threading.Thread(target=ask) for _ in range(count)]
            for client in clients:
                client.start()
            time.sleep(0.4 if count == 1 else 1.5)
            seconds, code, log = server.stop()
            for client in clients:
                client.join()
    assert (code, seconds < 5) == (130, True), (seconds, log)
    assert "Traceback" not in log
    assert [item.number for item in list_imports(database)] == [1]
    assert not list(start_server.temporary.iterdir())


def test_connections_that_are_reset_at_once(start_server):
    """The event loop of Python stops listening on Windows after the first of them."""
    # Closing a connection with this setting resets it.
    linger = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)
    with start_server(*serve()) as server:
        for _ in range(200):
            connection = socket.create_connection(("127.0.0.1", server.port))
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
            connection.close()
        assert server.request("GET", "/").status == 200
        seconds, code, log = server.stop()
    assert (code, seconds < 5) == (130, True), log
    assert "ERROR" not in log and "Traceback" not in log


def test_many_open_connections(start_server):
    """An event loop with `select` ends the server at 512 connections on Windows."""
    count = 600 if sys.platform == "win32" else 100  # other systems limit the open files
    with start_server(*serve()) as server, ExitStack() as opened:
        for _ in range(count):
            opened.enter_context(socket.create_connection(("127.0.0.1", server.port)))
        assert server.request("GET", "/").status == 200
        seconds, code, log = server.stop()
    assert (code, seconds < 5) == (130, True), log


def test_ac1_4_stopped_during_an_upload(start_server):
    with start_server(*serve()) as server:
        # The port is open a moment before the server reads from it.
        assert server.request("GET", "/").status == 200
        head = f"POST /import HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
        head += f"Origin: http://127.0.0.1:{server.port}\r\nContent-Length: 1000\r\n\r\n"
        with socket.create_connection(("127.0.0.1", server.port)) as connection:
            connection.sendall(head.encode() + b"--x")
            seconds, code, log = server.stop()
    assert (code, seconds < 5) == (130, True), log
    assert "Traceback" not in log


def test_r11_and_r12_over_a_real_connection(start_server):
    with start_server(*serve()) as server:
        host = f"127.0.0.1:{server.port}"
        own = f"Host: {host}\r\nOrigin: http://{host}\r\n"

        def answer(head, body=b""):
            received = server.talk(head.encode() + b"\r\n" + body)
            status = int(received.split(b" ", 2)[1])
            for name, value in SECURITY_HEADERS.items():
                assert received.lower().count(f"{name}: {value}\r\n".lower().encode()) == 1
            assert b"no-store" in received and received.endswith(b"</html>")
            assert b"server:" not in received.lower()
            return status, received

        # AC11.1: the HTTP parser itself refuses these before our own check
        end = "Connection: close\r\n"
        assert answer(f"GET / HTTP/1.1\r\n{end}")[0] == 403
        assert answer(f"GET / HTTP/1.1\r\nHost: {host}\r\nHost: {host}\r\n{end}")[0] == 403
        assert answer("GET / HTTP/1.0\r\n")[0] == 403
        assert answer(f"GET / HTTP/1.1\r\nHost: evil.example\r\n{end}")[0] == 403
        assert answer("this is not HTTP\r\n")[0] == 400

        # Refused before the body is there, and before it is asked for
        head = "POST /import HTTP/1.1\r\n"
        assert answer(f"{head}Host: {host}\r\nContent-Length: 5\r\n", b"12345")[0] == 403
        with socket.create_connection(("127.0.0.1", server.port), timeout=10) as connection:
            length = "Expect: 100-continue\r\nContent-Length: 200000000\r\n\r\n"
            connection.sendall(f"{head}{own}{length}".encode())
            assert connection.recv(100).startswith(b"HTTP/1.1 413 ")

        # AC12.1: a browser that sends everything first still gets the answer
        body = bytes(200 * 1024 * 1024)
        refused = server.request("POST", "/import", body)
        assert refused.status == 413 and b"151 MB" in refused.content
        chunked = server.request(
            "POST",
            "/changes",
            iter([bytes(1000)] * 200),
            **{"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert chunked.status == 413 and b"100 KB" in chunked.content
        assert server.request("GET", "/").status == 200
        log = server.stop()[2]
    assert "Traceback" not in log and "evil.example" not in log
    assert re.search(r" INFO refused request: 403 in \d+ ms\n", log)


def test_ac13_4_the_log_of_the_command(start_server):
    with start_server(*serve()) as server:
        server.request("GET", "/secret-page?secret=1")
        server.send_form("/import", files=SAMPLE_FILES.items())
        log = server.stop()[2]
    assert "unknown address: 404" in log
    assert "Import 1 saved: 15 parts, 16 BOM links, 11 documents" in log
    for hidden in ("secret", ".csv", "/jobs/", "Uvicorn", "Traceback"):
        assert hidden not in log


def test_ac15_5_the_other_commands_do_not_load_the_web_libraries():
    code = (
        "import sys, change_impact.cli as cli\n"
        "cli.main(['imports'])\n"
        "print([name for name in ('fastapi', 'uvicorn', 'jinja2') if name in sys.modules])"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.endswith("[]\n"), result.stderr
