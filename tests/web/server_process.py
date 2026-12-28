"""Runs the web page in its own process, and talks to it over real HTTP."""

import http.client
import os
import re
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

from web.browser import encode_multipart


class Server:
    """A running server, and plain HTTP requests to it."""

    def __init__(self, process, errors):
        self.process = process
        self._errors = errors
        line = process.stdout.readline()
        found = re.search(r"Open http://127\.0\.0\.1:(\d+) in your browser", line)
        assert found, line + self.log
        self.port = int(found[1])

    @property
    def log(self):
        return self._errors.read_text(encoding="utf-8")

    def request(self, method, address, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        origin = f"http://127.0.0.1:{self.port}"
        own = {"Origin": origin, "Sec-Fetch-Site": "same-origin"} if method == "POST" else {}
        connection.request(method, address, body, own | headers)
        response = connection.getresponse()
        response.content = response.read()
        connection.close()
        return response

    def send_form(self, address, fields=(), files=()):
        body, kind = encode_multipart(list(fields), list(files))
        return self.request("POST", address, body, **{"Content-Type": kind})

    def follow(self, response):
        """Follow the answer to a form to the outcome of its job, and return its address."""
        assert response.status == 303, response.content
        address = response.getheader("Location")
        end = time.monotonic() + 60
        while True:
            page = self.request("GET", address)
            if following := page.getheader("Location"):
                address = following
            elif b'http-equiv="refresh"' not in page.content:
                return address
            else:
                assert time.monotonic() < end, page.content
                time.sleep(0.05)

    def talk(self, data):
        """Send bytes as they are, and return everything that comes back."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as connection:
            connection.sendall(data)
            received = b""
            while piece := connection.recv(65536):
                received += piece
        return received

    def stop(self):
        """Stop it as Ctrl+C does, and return the seconds, the exit code and the messages."""
        start = time.monotonic()
        # Windows cannot send Ctrl+C to one process only. The command handles both in one way.
        self.process.send_signal(
            signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT
        )
        code = self.process.wait(timeout=20)
        return time.monotonic() - start, code, self.log

    def wait_for_log(self, text):
        end = time.monotonic() + 20
        while text not in self.log:
            assert time.monotonic() < end, self.log
            time.sleep(0.02)


@contextmanager
def run_server(folder, *command):
    """Run a command in this folder, with its own temporary folder there, without any key."""
    temporary = folder / "temporary"
    temporary.mkdir(exist_ok=True)
    environment = {name: value for name, value in os.environ.items() if "ANTHROPIC" not in name}
    environment |= {name: str(temporary) for name in ("TEMP", "TMP", "TMPDIR")}
    environment["PYTHONIOENCODING"] = "utf-8"
    errors = folder / "errors.txt"
    with errors.open("w") as target:
        process = subprocess.Popen(
            [sys.executable, *map(str, command)],
            cwd=folder,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=target,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    try:
        yield Server(process, errors)
    finally:
        process.kill()  # only this process, if it still runs
        process.wait()
        process.stdout.close()


def serve(*options):
    return ("-m", "change_impact", "serve", "--port", "0", *options)
