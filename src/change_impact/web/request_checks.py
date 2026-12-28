"""Decides which requests the app gets: only our own pages, and only up to a size.

This is around the whole app. It also adds the security headers to every response, writes the log,
and makes sure that no exception reaches the server, which would log its message.
"""

import logging
import time
from collections.abc import Callable

from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

MEGABYTE = 1024 * 1024
IMPORT_PATH = "/import"
MAX_IMPORT_MEGABYTES = 151  # three files of 50 MB, and the form around them
MAX_FORM_KILOBYTES = 100
MAX_FORM_BYTES = MAX_FORM_KILOBYTES * 1024
MAX_DISCARDED_BYTES = 300 * MEGABYTE

STYLESHEET_PATH = "/style.css"
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self'; "
    "base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    # Not "no-referrer": browsers would then send "Origin: null" with our own forms.
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}

ErrorPage = Callable[[int, str, str], bytes]
"""Makes a complete page from a status code, what happened, and what to do next."""


class _BodyTooLargeError(Exception):
    pass


class RequestChecks:
    """An ASGI middleware. It refuses a request before anything of its body is used."""

    def __init__(self, app: ASGIApp, port: int, error_page: ErrorPage) -> None:
        self._app = app
        self._port = port
        self._error_page = error_page
        names = ("127.0.0.1", "localhost")
        self._hosts = {f"{name}:{port}".encode() for name in names}
        if port == 80:  # browsers leave out the usual port
            self._hosts |= {name.encode() for name in names}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        exchange = _Exchange(scope, receive, send)
        kind = "refused request"
        try:
            refusal = self._find_refusal(scope) or self._check_length(scope)
            if refusal is None:
                try:
                    exchange.limit = _body_limit(scope)
                    if scope["method"] not in ("GET", "HEAD") and scope["path"] != IMPORT_PATH:
                        # The app does not read every body, for example if a form has no fields.
                        await exchange.read_body()
                    await self._app(scope, exchange.receive, exchange.send)
                except _BodyTooLargeError:
                    pass
                if exchange.is_too_large:
                    refusal = _describe_limit(scope)
                else:
                    kind = getattr(scope.get("route"), "name", "unknown address")
            if refusal is not None:
                await exchange.refuse(refusal[0], self._error_page(*refusal))
        except ClientDisconnect:
            kind = "lost connection"
        except Exception as error:
            # The app has an error page for this, so there is usually an answer already.
            logger.error("Unexpected problem: %s", type(error).__name__)
            if exchange.status is None:
                await exchange.refuse(500, self._error_page(500, *UNEXPECTED))
        logger.info("%s: %s in %.0f ms", kind, exchange.status, exchange.milliseconds)

    def _find_refusal(self, scope: Scope) -> tuple[int, str, str] | None:
        headers: dict[bytes, list[bytes]] = {}
        for name, value in scope["headers"]:
            headers.setdefault(name.lower(), []).append(value)
        hosts = headers.get(b"host", [])
        if len(hosts) != 1 or hosts[0] not in self._hosts:
            return self._describe_wrong_host()
        if not {b"same-origin", b"none"}.issuperset(headers.get(b"sec-fetch-site", [])):
            return 403, *_OTHER_SITE
        if scope["method"] not in ("GET", "HEAD") and headers.get(b"origin") != [
            b"http://" + hosts[0]
        ]:
            return 403, *_OTHER_SITE
        return None

    def wrong_host_page(self) -> tuple[int, bytes]:
        refusal = self._describe_wrong_host()
        return refusal[0], self._error_page(*refusal)

    def damaged_request_page(self) -> bytes:
        return self._error_page(400, "The request was damaged.", "Go to the start page.")

    def _describe_wrong_host(self) -> tuple[int, str, str]:
        return (
            403,
            "This address does not belong to the tool, so the request was refused.",
            f"Type http://127.0.0.1:{self._port} in the address bar of your browser.",
        )

    @staticmethod
    def _check_length(scope: Scope) -> tuple[int, str, str] | None:
        """Refuse a body that is too large by its own account. Others are counted later."""
        for name, value in scope["headers"]:
            if name.lower() == b"content-length" and (
                not value.isdigit() or int(value) > _body_limit(scope)
            ):
                return _describe_limit(scope)
        return None


class _Exchange:
    """One request and its response."""

    def __init__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.limit = 0
        self.is_too_large = False
        self.status: int | None = None
        self._scope = scope
        self._receive = receive
        self._send = send
        self._received = 0
        self._body_ended = False
        self._body: bytes | None = None
        self._start = time.perf_counter()

    @property
    def milliseconds(self) -> float:
        return (time.perf_counter() - self._start) * 1000

    async def receive(self) -> Message:
        """Pass on the body, but never more than the limit."""
        if self._body is not None:
            body, self._body = self._body, None
            return {"type": "http.request", "body": body, "more_body": False}
        return await self._receive_piece()

    async def read_body(self) -> None:
        """Read the whole body, if it is not above the limit, before the app sees any of it."""
        pieces = []
        while not self._body_ended:
            message = await self._receive_piece()
            if message["type"] == "http.disconnect":
                raise ClientDisconnect
            pieces.append(message.get("body", b""))
        self._body = b"".join(pieces)

    async def _receive_piece(self) -> Message:
        message = await self._read()
        if self._received > self.limit:
            self.is_too_large = True
            raise _BodyTooLargeError
        return message

    async def _read(self) -> Message:
        message = await self._receive()
        self._received += len(message.get("body", b""))
        self._body_ended = not message.get("more_body", False)
        return message

    async def send(self, message: Message) -> None:
        if self.is_too_large and self.status is None:
            return  # the app noticed the exception, but the answer is ours
        if message["type"] == "http.response.start":
            self.status = message["status"]
            added = dict(SECURITY_HEADERS)
            is_stylesheet = self._scope["path"] == STYLESHEET_PATH and self.status == 200
            added["Cache-Control"] = "no-cache" if is_stylesheet else "no-store"
            headers = [(name.lower().encode(), value.encode()) for name, value in added.items()]
            message = {**message, "headers": [*message.get("headers", []), *headers]}
        await self._send(message)

    async def refuse(self, status: int, page: bytes) -> None:
        """Send the page at once, then throw away the rest of the body before closing.

        A browser that is still sending would not show the page if the connection just closed.
        """
        has_body = not self._body_ended and _announces_body(self._scope)
        headers = [
            (b"content-type", b"text/html; charset=utf-8"),
            (b"content-length", str(len(page)).encode()),
        ]
        if has_body:
            headers.append((b"connection", b"close"))
        self.is_too_large = False  # from here on, `send` is ours
        await self.send({"type": "http.response.start", "status": status, "headers": headers})
        await self.send({"type": "http.response.body", "body": page, "more_body": has_body})
        if has_body:
            while not self._body_ended and self._received <= MAX_DISCARDED_BYTES:
                await self._read()
            await self.send({"type": "http.response.body", "body": b"", "more_body": False})


UNEXPECTED = (
    "There was an unexpected problem.",
    "Go to the start page and try again. The server is still running.",
)
_OTHER_SITE = (
    "This request came from another website or address, so it was refused. Nothing was changed "
    "or sent.",
    "Open the start page of the tool, and use its own forms and links.",
)


def _announces_body(scope: Scope) -> bool:
    return any(
        name.lower() == b"transfer-encoding"
        or (name.lower() == b"content-length" and value != b"0")
        for name, value in scope["headers"]
    )


def _body_limit(scope: Scope) -> int:
    return MAX_IMPORT_MEGABYTES * MEGABYTE if scope["path"] == IMPORT_PATH else MAX_FORM_BYTES


def _describe_limit(scope: Scope) -> tuple[int, str, str]:
    if scope["path"] == IMPORT_PATH:
        return (
            413,
            f"The three files are larger than the limit of {MAX_IMPORT_MEGABYTES} MB in total, so "
            "nothing was imported.",
            "Each file can have at most 50 MB. Choose smaller files.",
        )
    return (
        413,
        f"The form is larger than the limit of {MAX_FORM_KILOBYTES} KB, so it was not used.",
        "Shorten what you entered. A change request can have at most 20,000 bytes.",
    )
