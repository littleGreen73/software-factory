import pytest


@pytest.fixture
def no_external_network(monkeypatch):
    import socket

    lookup = socket.getaddrinfo
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex

    def check(address):
        if isinstance(address, tuple) and address[0] not in ("localhost", "127.0.0.1", "::1"):
            raise AssertionError("Provider tests must not use external networking")

    def guarded_lookup(host, *args, **kwargs):
        check((host,))
        return lookup(host, *args, **kwargs)

    def guarded_connect(self, address):
        check(address)
        return connect(self, address)

    def guarded_connect_ex(self, address):
        check(address)
        return connect_ex(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_lookup)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)


def pytest_addoption(parser):
    parser.addoption("--legacy", action="store_true", help="Execute all existing PS/Node suites with local fakes")
    parser.addoption("--legacy-timeout", type=int, default=1800, help="Seconds per legacy suite")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--legacy"):
        skip = pytest.mark.skip(reason="Legacy execution requires explicit --legacy; no Python parity implied")
        for item in items:
            if "legacy" in item.keywords:
                item.add_marker(skip)
