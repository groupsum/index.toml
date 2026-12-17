import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from importlib.metadata import version as distribution_version
from pathlib import Path

import pytest
from packaging.utils import (
    canonicalize_name,
    parse_sdist_filename,
    parse_wheel_filename,
)

pytestmark = pytest.mark.release_wheels


def test_release_inventory_validates_the_complete_candidate(
    request: pytest.FixtureRequest,
) -> None:
    root = Path(__file__).resolve().parents[1]
    artifact_dir = request.config.getoption("--release-wheel-dir").resolve()
    subprocess.run(
        [
            sys.executable,
            str(root / "tools/pypi_release.py"),
            "inventory",
            str(artifact_dir),
        ],
        cwd=root,
        check=True,
        timeout=120,
    )
    release = json.loads((artifact_dir / "inventory.json").read_text(encoding="utf-8"))
    assert {name for files in release.values() for name in files} == {
        path.name
        for path in artifact_dir.iterdir()
        if path.name.endswith((".whl", ".tar.gz"))
    }


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "installed_candidate" not in metafunc.fixturenames:
        return
    artifact_dir = metafunc.config.getoption("--release-wheel-dir")
    if artifact_dir is None:
        metafunc.parametrize("installed_candidate", [])
        return
    root = Path(__file__).resolve().parents[1]
    metadata = json.loads(
        subprocess.check_output(
            [
                "uv",
                "workspace",
                "metadata",
                "--locked",
                "--preview-features",
                "workspace-metadata",
            ],
            cwd=root,
            text=True,
            encoding="utf-8",
        )
    )
    members = {
        canonicalize_name(row["name"]): Path(row["path"])
        for row in metadata["members"]
        if Path(row["path"]).resolve() != root
    }
    artifacts = {}
    for extension, parse in (
        ("whl", parse_wheel_filename),
        ("tar.gz", parse_sdist_filename),
    ):
        for artifact in artifact_dir.resolve().glob(f"*.{extension}"):
            name, version, *_ = parse(artifact.name)
            key = name, extension
            assert key not in artifacts, f"Multiple {extension} files for {name}"
            artifacts[key] = artifact, str(version)
    assert members and set(artifacts) == {
        (name, extension) for name in members for extension in ("whl", "tar.gz")
    }, "Artifacts must account for every locked distribution"
    wheels = {name: artifacts[name, "whl"][0] for name in members}
    metafunc.parametrize(
        "installed_candidate",
        [
            pytest.param(
                (name, members[name], artifact, version, wheels),
                id=f"{name}-{extension}",
            )
            for (name, extension), (artifact, version) in sorted(artifacts.items())
        ],
    )


def test_each_distribution_from_outside_checkout(
    installed_candidate: tuple[str, Path, Path, str, dict[str, Path]], tmp_path: Path
) -> None:
    name, source, artifact, version, wheels = installed_candidate
    shutil.copytree(source / "tests", tmp_path / "tests")
    environment = tmp_path / "venv"
    executable = environment / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    constraints = tmp_path / "candidate-constraints.txt"
    constraints.write_text(
        "\n".join(
            f"{sibling} @ {wheel.as_uri()}"
            for sibling, wheel in wheels.items()
            if sibling != name
        ),
        encoding="utf-8",
    )

    def run(*argv: str | Path) -> None:
        result = subprocess.run(
            [str(part) for part in argv],
            cwd=tmp_path,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=120,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    run("uv", "venv", "--python", sys.executable, environment)
    run(
        "uv",
        "pip",
        "install",
        "--python",
        executable,
        "--constraint",
        constraints,
        artifact,
        f"pytest=={pytest.__version__}",
    )
    run("uv", "pip", "check", "--python", executable)
    run(
        executable,
        "-I",
        "-c",
        "from importlib.metadata import distribution; from pathlib import Path; import sys; "
        "d = distribution(sys.argv[1]); assert d.version == sys.argv[2]; "
        "assert Path(d.locate_file('')).resolve().is_relative_to(Path(sys.prefix).resolve())",
        name,
        version,
    )
    report = tmp_path / "native-tests.xml"
    run(
        executable,
        "-I",
        "-m",
        "pytest",
        "--import-mode=importlib",
        "--junitxml",
        report,
        "-q",
        "tests",
    )
    assert any(
        case.find("skipped") is None for case in ET.parse(report).iter("testcase")
    ), f"No native tests passed for {name}"
    if artifact.suffix == ".whl" and sys.version_info[:2] in {(3, 12), (3, 14)}:
        run("readme-standards", "check", "--root", source, "--wheel", artifact)
        for example in sorted((source / "examples").glob("*.py")):
            run(executable, "-I", example)
    if sys.version_info < (3, 15):
        run(
            "uv",
            "pip",
            "install",
            "--python",
            executable,
            f"license-gate=={distribution_version('license-gate')}",
        )
        run(
            executable,
            "-I",
            "-m",
            "pytest",
            "--pylicense-package=" + name,
            "--pylicense-mode=aggregate",
            "--ignore=tests",
            "-q",
        )


@pytest.mark.parametrize("upgrade", [False, True])
def test_release_candidate_wheels(request, tmp_path, mixed_workspace, upgrade):
    wheel_dir = request.config.getoption("--release-wheel-dir").resolve()
    wheels = sorted(wheel_dir.glob("*.whl"))
    assert wheels, "Supply the wheels from a qualified release candidate"
    uv = shutil.which("uv")
    assert uv, "uv is required to install the release candidate"
    environment = tmp_path / "installed"
    scripts = environment / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")

    def run(*args):
        result = subprocess.run(
            [str(arg) for arg in args],
            cwd=tmp_path,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=120,
            check=False,
        )
        assert result.returncode == 0, result.stderr or result.stdout

    run(uv, "venv", "--python", sys.executable, environment)
    run(uv, "pip", "install", "--python", python, *wheels)
    root, index, _ = mixed_workspace
    facade = shutil.which("index-toml", path=str(scripts))
    standalone = shutil.which("index-toml-cli", path=str(scripts))
    assert facade and standalone
    repository_index = Path(__file__).resolve().parents[1] / "index.toml"
    for executable in (facade, standalone):
        run(executable, "--file", repository_index, "validate")
        run(executable, "--file", repository_index, "resolve")
    if upgrade:
        run(facade, "--file", index.path, "upgrade", "--to", "1.1.0", "--write")
    for command in (facade, standalone):
        run(command, "--file", index.path, "validate")
        for adapter in ("python", "cargo", "pnpm"):
            run(
                command,
                "--file",
                index.path,
                "check",
                "--workspace-root",
                root,
                "--adapter",
                adapter,
            )
            run(
                command,
                "--file",
                index.path,
                "sync",
                "--workspace-root",
                root,
                "--adapter",
                adapter,
            )
            run(
                command,
                "--file",
                index.path,
                "sync",
                "--workspace-root",
                root,
                "--adapter",
                adapter,
                "--write",
            )
