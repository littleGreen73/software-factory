import pytest


def pytest_addoption(parser):
    parser.addoption("--legacy", action="store_true", help="Execute all existing PS/Node suites with local fakes")
    parser.addoption("--legacy-timeout", type=int, default=1800, help="Seconds per legacy suite")


def pytest_collection_modifyitems(config, items):
    if not config.getoption("--legacy"):
        skip = pytest.mark.skip(reason="Legacy execution requires explicit --legacy; no Python parity implied")
        for item in items:
            if "legacy" in item.keywords:
                item.add_marker(skip)
