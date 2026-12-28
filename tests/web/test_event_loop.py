"""The event loop goes on listening after a connection that could not be accepted."""

import asyncio
import errno
import sys

import pytest

from change_impact.web.event_loop import new_event_loop

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="only Windows needs our own loop")


@pytest.mark.parametrize(("code", "is_logged"), [(64, False), (10055, True)])
def test_a_failed_accept_does_not_stop_the_server(monkeypatch, caplog, code, is_logged):
    monkeypatch.setattr("change_impact.web.event_loop._PAUSE_SECONDS", 0.05)
    accept = asyncio.IocpProactor.accept
    failures = [OSError(errno.EINVAL, "", None, code) for _ in range(3)]

    def fail_first(self, listener):
        if failures:
            raise failures.pop()
        return accept(self, listener)

    monkeypatch.setattr(asyncio.IocpProactor, "accept", fail_first)

    async def connect():
        def answer(reader, writer):
            writer.write(b"hello")
            writer.close()

        async with await asyncio.start_server(answer, "127.0.0.1", 0) as server:
            reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
            received = await reader.read()
            writer.close()
        asyncio.get_running_loop().call_exception_handler(
            {"message": "failed", "exception": OSError(errno.EINVAL, "", None, code)}
        )
        return received

    with asyncio.Runner(loop_factory=new_event_loop) as runner:
        assert runner.run(asyncio.wait_for(connect(), 10)) == b"hello"
    assert not failures
    assert bool(caplog.records) == is_logged
