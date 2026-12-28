"""The event loop goes on listening after a connection that could not be accepted."""

import asyncio
import errno
import sys
from contextlib import suppress

import pytest

from change_impact.web.event_loop import new_event_loop

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="only Windows needs our own loop")


@pytest.mark.parametrize("moment", ["at once", "later"])
@pytest.mark.parametrize(("code", "lines"), [(64, 0), (10024, 3), (10055, 3)])
def test_a_failed_accept_does_not_stop_the_server(monkeypatch, caplog, moment, code, lines):
    """Each failure is logged once, except for a lost connection (compare R13)."""
    monkeypatch.setattr("change_impact.web.event_loop._PAUSE_SECONDS", 0.05)
    failures = [OSError(errno.EINVAL, "", None, code) for _ in range(3)]
    accept, register = asyncio.IocpProactor.accept, asyncio.IocpProactor._register

    def fail_at_once(self, listener):
        if failures:
            raise failures.pop()
        return accept(self, listener)

    def fail_later(self, overlapped, item, finish):
        def fail(*arguments):
            connection, _ = finish(*arguments)
            connection.close()
            raise failures.pop()

        is_failing = failures and finish.__name__ == "finish_accept"
        return register(self, overlapped, item, fail if is_failing else finish)

    if moment == "at once":
        monkeypatch.setattr(asyncio.IocpProactor, "accept", fail_at_once)
    else:
        monkeypatch.setattr(asyncio.IocpProactor, "_register", fail_later)

    async def connect():
        def answer(reader, writer):
            writer.write(b"hello")
            writer.close()

        received = b""
        async with await asyncio.start_server(answer, "127.0.0.1", 0) as server:
            while not received:  # a later failure ends the connection that was made
                reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
                with suppress(ConnectionError):
                    received = await reader.read()
                writer.close()
        return received

    with asyncio.Runner(loop_factory=new_event_loop) as runner:
        assert runner.run(asyncio.wait_for(connect(), 10)) == b"hello"
    assert not failures
    assert [record.exc_info[1].winerror for record in caplog.records] == [code] * lines
