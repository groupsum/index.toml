import os
import shutil
import subprocess
import sys

import pytest

pytestmark = pytest.mark.release_wheels


@pytest.mark.parametrize("upgrade", [False, True])
def test_release_candidate_wheels(request, tmp_path, mixed_workspace, upgrade):
    wheel_dir = request.config.getoption("--release-wheel-dir").resolve()
    wheels = sorted(wheel_dir.glob("*.whl"))
    assert {wheel.name.split("-", 1)[0] for wheel in wheels} == {
        "index_toml", "index_toml_cli", "index_toml_contracts", "index_toml_core",
        "index_toml_adapter_python", "index_toml_adapter_cargo", "index_toml_adapter_pnpm",
    }
    assert len(wheels) == 7, "Supply one wheel per distribution from the same release candidate"
    assert len({wheel.name.split("-")[1] for wheel in wheels}) == 1
    uv = shutil.which("uv")
    assert uv, "uv is required to install the release candidate"
    environment = tmp_path / "installed"
    scripts = environment / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")

    def run(*args):
        result = subprocess.run(
            [str(arg) for arg in args], cwd=tmp_path, text=True, encoding="utf-8",
            capture_output=True, timeout=120, check=False,
        )
        assert result.returncode == 0, result.stderr or result.stdout

    run(uv, "venv", "--python", sys.executable, environment)
    run(uv, "pip", "install", "--python", python, *wheels)
    root, index, _ = mixed_workspace
    facade = shutil.which("index-toml", path=str(scripts))
    standalone = shutil.which("index-toml-cli", path=str(scripts))
    assert facade and standalone
    if upgrade:
        run(facade, "--file", index.path, "upgrade", "--to", "1.1.0", "--write")
    for command in (facade, standalone):
        run(command, "--file", index.path, "validate")
        for adapter in ("python", "cargo", "pnpm"):
            run(command, "--file", index.path, "check", "--workspace-root", root, "--adapter", adapter)
            run(command, "--file", index.path, "sync", "--workspace-root", root, "--adapter", adapter)
            run(command, "--file", index.path, "sync", "--workspace-root", root, "--adapter", adapter, "--write")
