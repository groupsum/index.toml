import shutil
import subprocess
import sysconfig
from pathlib import Path

import pytest
from index_toml import IndexFile


def pytest_addoption(parser):
    parser.addoption("--planned-index-features", action="store_true")
    parser.addoption("--release-wheel-dir", type=Path)


def pytest_configure(config):
    config.addinivalue_line("markers", "planned_index_feature: acceptance test for planned index behavior")
    config.addinivalue_line("markers", "release_wheels: requires a directory of release candidate wheels")


def pytest_collection_modifyitems(config, items):
    pending = pytest.mark.skip(reason="Planned index feature. Run with --planned-index-features.")
    wheels_required = pytest.mark.skip(reason="Supply candidate wheels with --release-wheel-dir.")
    for item in items:
        if item.get_closest_marker("planned_index_feature") and not config.getoption("--planned-index-features"):
            item.add_marker(pending)
        if item.get_closest_marker("release_wheels") and config.getoption("--release-wheel-dir") is None:
            item.add_marker(wheels_required)


@pytest.fixture(params=["index-toml", "index-toml-cli"])
def run_index_cli(request):
    executable = shutil.which(request.param, path=sysconfig.get_path("scripts"))
    assert executable, f"Install the workspace console scripts before running {request.param} tests"

    def run(path, *args):
        return subprocess.run(
            [executable, "--file", str(path), *args],
            text=True, encoding="utf-8", capture_output=True, timeout=20, check=False,
        )

    return run


@pytest.fixture
def mixed_workspace(tmp_path, run_index_cli):
    root = tmp_path / "workspace"
    shutil.copytree(Path(__file__).parent / "fixtures/mixed-workspace", root)
    index = IndexFile(root / "index.toml")
    index.initialize()
    index.add_layer("base", order=0)
    index.add_package("pnpm-root", layer="base", order=0, path=".", ecosystem="npm", name="fixture-workspace")
    for adapter, ecosystem, directory, app, shared in (
        ("python", "pypi", "python", "index-toml-fixture-app", "index-toml-fixture-shared"),
        ("cargo", "cargo", "rust", "rust-app", "shared"),
        ("pnpm", "npm", "web", "@example/app", "@example/shared"),
    ):
        index.add_package(
            f"{adapter}-shared", layer="base", order=0, path=f"{directory}/shared",
            ecosystem=ecosystem, name=shared,
        )
        index.add_package(
            f"{adapter}-app", layer="base", order=1, path=f"{directory}/app",
            ecosystem=ecosystem, name=app, dependencies=[f"{adapter}-shared"],
        )

    def cli(*args):
        return run_index_cli(index.path, *args)

    return root, index, cli
