import ipaddress
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest

from vektr_ops.store import LocalStore


@pytest.fixture
def store(tmp_path):
    """A local store in a temporary directory."""
    return LocalStore(tmp_path / "store")


def _local(address) -> bool:
    """A Unix socket or a loopback address; a host name is never resolved."""
    if not isinstance(address, tuple):
        return True
    try:
        return ipaddress.ip_address(address[0]).is_loopback
    except ValueError:
        return address[0] == "localhost"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No test reaches the network: a connection anywhere but this machine raises."""
    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def refuse(address):
        raise RuntimeError(f"a test tried to reach the network: {address!r}")

    def connect(self, address):
        return real_connect(self, address) if _local(address) else refuse(address)

    def connect_ex(self, address):
        return real_connect_ex(self, address) if _local(address) else refuse(address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    real_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        return real_getaddrinfo(host, *args, **kwargs) if host is None or _local((host,)) else refuse((host,))

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
