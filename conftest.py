"""Workspace defaults for pytest."""

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Audit the installed distribution when License Gate is available."""
    if getattr(config.option, "pylicense_package", "") is None:
        config.option.pylicense_package = "index.toml"
