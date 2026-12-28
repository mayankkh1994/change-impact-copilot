"""The event loop of the server, which goes on when a browser cancels a connection at once.

On Windows, the loop of Python stops listening for good if one connection is reset before it is
accepted. The other loop, with `select`, does not, but it ends the server at 512 connections.
"""

import asyncio
import sys

if sys.platform == "win32":
    # These errors are about one connection, so the next one can be accepted at once:
    # ERROR_NETNAME_DELETED, ERROR_CONNECTION_ABORTED, WSAECONNABORTED, WSAECONNRESET, WSAENOTCONN
    _LOST_CONNECTION = {64, 1236, 10053, 10054, 10057}
    _PAUSE_SECONDS = 1.0
    """After any other error, such as too many open sockets, which would come back at once."""

    class _Proactor(asyncio.IocpProactor):
        def accept(self, listener):
            return asyncio.ensure_future(self._accept_next(listener))

        async def _accept_next(self, listener):
            while True:
                accepted = None
                try:
                    accepted = super().accept(listener)
                    return await accepted
                except OSError as error:
                    if listener.fileno() == -1:  # the server stops
                        raise
                    if accepted is None:  # Python itself reports only the later failures
                        asyncio.get_running_loop().call_exception_handler(
                            {"message": "Accept failed on a socket", "exception": error}
                        )
                    lost = error.winerror in _LOST_CONNECTION
                await asyncio.sleep(0 if lost else _PAUSE_SECONDS)

    def new_event_loop() -> asyncio.AbstractEventLoop:
        loop = asyncio.ProactorEventLoop(_Proactor())
        loop.set_exception_handler(_report)
        return loop

    def _report(loop: asyncio.AbstractEventLoop, context: dict) -> None:
        """Log every error as usual, except for lost connections."""
        if getattr(context.get("exception"), "winerror", None) not in _LOST_CONNECTION:
            loop.default_exception_handler(context)

else:
    new_event_loop = asyncio.SelectorEventLoop
