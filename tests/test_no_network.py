"""The guard that keeps every test off the network (005 AC15.1)."""

import socket

import pytest


def test_ac15_1_only_this_computer_can_be_reached(no_network):
    with socket.socket() as listener, socket.socket() as client:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        client.connect(listener.getsockname())
    assert not no_network

    with socket.socket() as client:
        for connect in (client.connect, client.connect_ex):
            for host in ("192.0.2.1", "localhost", "127.0.0.1.example.com"):
                with pytest.raises(OSError, match="must not use the network"):
                    connect((host, 9))
    for name in ("example.com", "localhost"):
        with pytest.raises(OSError, match="must not use the network"):
            socket.getaddrinfo(name, 443)
    assert len(no_network) == 8
    no_network.clear()  # so that this test does not fail itself
