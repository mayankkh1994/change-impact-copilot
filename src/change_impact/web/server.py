"""Runs the app on this computer only."""

import logging
import signal
import socket
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import h11
import uvicorn
from uvicorn.protocols.http.h11_impl import H11Protocol

from change_impact.api_key import find_api_key
from change_impact.model_client import ModelClient
from change_impact.web.app import create_app, make_anthropic_client
from change_impact.web.request_checks import SECURITY_HEADERS, RequestChecks
from change_impact.web.workspace import wait_for_imports

HOST = "127.0.0.1"  # there is no login, so no other computer may connect
GRACE_SECONDS = 2  # for requests that are still running when the server stops


class PortError(Exception):
    """The port cannot be used. The message is safe to display."""


def open_socket(port: int) -> socket.socket:
    """Listen on a port of this computer, or on any free one if it is 0."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            # Without this, another program could listen on the same port at the same time.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, port))
        listener.listen()
    except OSError as error:
        listener.close()
        raise PortError(
            f"Port {port} cannot be used ({type(error).__name__}). Another program, or this tool "
            "itself, may already use it. Choose another one with --port, such as --port 8001."
        ) from error
    return listener


def serve(
    database: str,
    port: int,
    find_key: Callable[[], str] = find_api_key,
    make_client: Callable[[str], ModelClient] = make_anthropic_client,
    banner: str | None = None,
) -> None:
    """Run the server until Ctrl+C, and then raise KeyboardInterrupt with what the user must know.

    Raise PortError or StorageError if it cannot start.
    """
    _log_to_standard_error()
    # Ctrl+Break and a request to terminate must clean up in the same way as Ctrl+C.
    for name in ("SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    # This finds a database that cannot be used before the server starts.
    wait_for_imports(database, threading.Event())

    with open_socket(port) as listener:
        port = listener.getsockname()[1]
        app, workspace = create_app(database, port, find_key, make_client, banner)
        may_be_sent = False
        try:
            config = uvicorn.Config(
                app,
                http=_protocol_for(app),
                ws="none",
                loop="change_impact.web.event_loop:new_event_loop",
                lifespan="off",
                workers=1,  # the results are in the memory of this process
                log_config=None,
                access_log=False,  # it would show addresses, which are not for the log
                proxy_headers=False,
                server_header=False,
                timeout_graceful_shutdown=GRACE_SECONDS,
            )
            print(f"Open http://{HOST}:{port} in your browser. Press Ctrl+C to stop.", flush=True)
            _Server(config, workspace.stop_waiting).run(sockets=[listener])
        except KeyboardInterrupt:
            pass
        finally:
            may_be_sent = workspace.ai_data_may_be_sent()
            left_folder = workspace.close()
    raise KeyboardInterrupt(_describe_end(may_be_sent, left_folder))


class _Server(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, on_stop: Callable[[], None]) -> None:
        super().__init__(config)
        self._on_stop = on_stop

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._on_stop()  # first, because this waits for the pages that are being made
        await super().shutdown(sockets)


def _describe_end(may_be_sent: bool, left_folder: Path | None) -> str:
    message = "The server has stopped, and its results are gone. An import is saved completely or "
    message += "not at all."
    if may_be_sent:
        message += (
            " An AI call was running: its data may already have been sent to Anthropic and charged."
        )
    if left_folder is not None:
        message += (
            f" The temporary folder {left_folder} could not be removed. It can hold uploaded "
            "files; delete it."
        )
    return message


def _protocol_for(app: RequestChecks) -> type[H11Protocol]:
    class Protocol(H11Protocol):
        """Answers a request that is not valid HTTP, which never reaches the app."""

        def send_400_response(self, msg: str) -> None:
            # The parser itself refuses a missing or repeated host, which is not an HTTP error
            # for us but an address that is not ours.
            if "Host" in str(sys.exception()):
                status, page = app.wrong_host_page()
            else:
                status, page = 400, app.damaged_request_page()
            headers = [
                *((name.encode(), value.encode()) for name, value in SECURITY_HEADERS.items()),
                (b"Cache-Control", b"no-store"),
                (b"Content-Type", b"text/html; charset=utf-8"),
                (b"Content-Length", str(len(page)).encode()),
                (b"Connection", b"close"),
            ]
            for event in (
                h11.Response(status_code=status, headers=headers),
                h11.Data(data=page),
                h11.EndOfMessage(),
            ):
                self.transport.write(self.conn.send(event))
            self.transport.close()

    return Protocol


class _SafeFormatter(logging.Formatter):
    """Shows our own messages, which have no data in them, and only the source of all others.

    A message of a library, or an exception, can hold a file name, a path or a piece of a form.
    """

    def format(self, record: logging.LogRecord) -> str:
        if record.name.partition(".")[0] == "change_impact":
            message = record.getMessage()
        else:
            message = f"message from {record.name}"
            if record.exc_info and record.exc_info[0] is not None:
                message += f": {record.exc_info[0].__name__}"
        return f"{self.formatTime(record)} {record.levelname} {message}"


def _log_to_standard_error() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_SafeFormatter())
    logging.basicConfig(handlers=[handler], level=logging.WARNING)
    logging.getLogger("change_impact").setLevel(logging.INFO)
    logging.captureWarnings(True)
