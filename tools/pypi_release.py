"""Inventory a build and verify sequential publication against its exact bytes."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from email.message import Message
from email.parser import BytesParser
from graphlib import TopologicalSorter
from pathlib import Path
from tarfile import open as open_tar
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from index_toml_contracts import read_workspace_toml
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import (
    canonicalize_name,
    parse_sdist_filename,
    parse_wheel_filename,
)

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = "inventory.json"


@dataclass(frozen=True)
class Project:
    version: str
    requires_python: str
    requirements: frozenset[str]


def workspace_projects() -> dict[str, Project]:
    data = json.loads(
        subprocess.check_output(
            [
                "uv",
                "workspace",
                "metadata",
                "--locked",
                "--preview-features",
                "workspace-metadata",
            ],
            cwd=ROOT,
            encoding="utf-8",
        )
    )
    members = {
        row["id"]: (canonicalize_name(row["name"]), Path(row["path"]))
        for row in data["members"]
        if Path(row["path"]).resolve() != ROOT
    }
    if not members or len({name for name, _ in members.values()}) != len(members):
        raise ValueError("Expected unique release projects in the locked workspace")
    projects: dict[str, Project] = {}
    for identifier, (name, path) in members.items():
        resolved = data["resolution"][identifier]
        projects[name] = Project(
            resolved["version"],
            read_workspace_toml(path / "pyproject.toml")["project"]["requires-python"],
            frozenset(
                members[edge["id"]][0]
                for edge in resolved.get("dependencies", [])
                if edge["id"] in members
            ),
        )
    order = TopologicalSorter(
        {name: project.requirements for name, project in sorted(projects.items())}
    ).static_order()
    return {name: projects[name] for name in order}


def metadata(path: Path) -> Message:
    if path.suffix == ".whl":
        with ZipFile(path) as archive:
            (record,) = [
                name
                for name in archive.namelist()
                if name.endswith(".dist-info/METADATA")
            ]
            return BytesParser().parsebytes(archive.read(record))
    with open_tar(path, "r:gz") as archive:
        (record,) = [
            name
            for name in archive.getnames()
            if name.count("/") == 1 and name.endswith("/PKG-INFO")
        ]
        stream = archive.extractfile(record)
        if stream is None:
            raise ValueError(f"Cannot read source distribution metadata: {path.name}")
        return BytesParser().parsebytes(stream.read())


def inventory(
    directory: Path, workspace: dict[str, Project]
) -> dict[str, dict[str, str]]:
    projects: dict[str, dict[str, str]] = {name: {} for name in workspace}
    for path in sorted(directory.iterdir()):
        if path.name in {INVENTORY, ".gitignore"}:
            continue
        parser = parse_wheel_filename if path.suffix == ".whl" else parse_sdist_filename
        name, version, *_ = parser(path.name)
        if name not in projects or str(version) != workspace[name].version:
            raise ValueError(f"Unexpected release artifact: {path.name}")
        info = metadata(path)
        if (
            canonicalize_name(info["Name"]) != name
            or info["Version"] != workspace[name].version
            or SpecifierSet(info["Requires-Python"])
            != SpecifierSet(workspace[name].requires_python)
        ):
            raise ValueError(f"Incorrect release metadata: {path.name}")
        requirements = [
            Requirement(value) for value in info.get_all("Requires-Dist", [])
        ]
        internal = [
            req for req in requirements if canonicalize_name(req.name) in projects
        ]
        if {canonicalize_name(req.name) for req in internal} != workspace[
            name
        ].requirements or any(
            req.url
            or not req.specifier.contains(
                workspace[canonicalize_name(req.name)].version
            )
            for req in internal
        ):
            raise ValueError(f"Incorrect internal dependencies: {path.name}")
        projects[name][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    for project, files in projects.items():
        if len(files) != 2 or sum(name.endswith(".whl") for name in files) != 1:
            raise ValueError(f"Expected one wheel and one source archive for {project}")
    return projects


def remote_files(project: str, version: str) -> dict[str, str]:
    try:
        request = Request(
            f"https://pypi.org/pypi/{project}/{version}/json",
            headers={"Cache-Control": "no-cache"},
        )
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return {}
        raise
    if any(file["yanked"] for file in payload["urls"]):
        raise ValueError(f"PyPI reports yanked files for {project} {version}")
    return {file["filename"]: file["digests"]["sha256"] for file in payload["urls"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation", choices=("inventory", "stage", "verify", "smoke", "version")
    )
    parser.add_argument("directory", type=Path, nargs="?")
    parser.add_argument("project", nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument(
        "--name", default="index.toml", help="workspace project for the version command"
    )
    args = parser.parse_args()
    workspace = workspace_projects()
    if args.operation == "version":
        name = canonicalize_name(args.name)
        print(workspace[name].version)
        return
    if args.directory is None:
        parser.error(f"{args.operation} requires a directory")
    if args.operation == "smoke":
        smoke(args.directory, workspace)
        return
    projects = inventory(args.directory, workspace)
    manifest = args.directory / INVENTORY
    if args.operation == "inventory":
        manifest.write_text(json.dumps(projects, indent=2) + "\n", encoding="utf-8")
        return
    if json.loads(manifest.read_text(encoding="utf-8")) != projects:
        raise ValueError("Candidate artifacts differ from the build inventory")
    name = canonicalize_name(args.project or "")
    if name not in workspace or args.project != name:
        parser.error(
            f"Select a project from the locked workspace: {', '.join(workspace)}"
        )
    version = workspace[name].version
    expected = projects[name]
    if args.operation == "verify":
        for attempt in range(24):
            actual = remote_files(name, version)
            if actual == expected:
                print(f"Verified {name} {version} on PyPI")
                return
            if actual.keys() - expected.keys() or any(
                expected[name] != digest for name, digest in actual.items()
            ):
                break
            if attempt < 23:
                time.sleep(5)
        raise ValueError(f"PyPI files differ from the candidate for {name}")
    prerequisites = set(workspace[name].requirements)
    for prerequisite in reversed(workspace):
        if prerequisite in prerequisites:
            prerequisites.update(workspace[prerequisite].requirements)
    for prerequisite in workspace:
        if (
            prerequisite in prerequisites
            and remote_files(prerequisite, workspace[prerequisite].version)
            != projects[prerequisite]
        ):
            raise ValueError(
                f"Verify {prerequisite} {workspace[prerequisite].version} on PyPI first"
            )
    existing = remote_files(name, version)
    if existing.keys() - expected.keys() or any(
        expected[name] != digest for name, digest in existing.items()
    ):
        raise ValueError(f"Existing PyPI files differ from the candidate for {name}")
    pending = expected.keys() - existing.keys()
    if not pending:
        print(f"{name} {version} is already published with the expected files")
        return
    if args.output is None:
        parser.error("stage requires an output directory")
    args.output.mkdir()
    for filename in sorted(pending):
        shutil.copyfile(args.directory / filename, args.output / filename)


def smoke(scripts: Path, workspace: dict[str, Project]) -> None:
    subprocess.run(
        [
            scripts / ("python.exe" if sys.platform == "win32" else "python"),
            "-I",
            "-c",
            "from importlib.metadata import version; import json, sys; "
            "assert all(version(name) == expected for name, expected in json.loads(sys.argv[1]).items())",
            json.dumps({name: project.version for name, project in workspace.items()}),
        ],
        check=True,
        cwd=scripts,
    )
    with tempfile.TemporaryDirectory() as directory:
        index = Path(directory) / "index.toml"
        fixture = ROOT / "tests/fixtures/mixed-workspace"
        subprocess.run([scripts / "index-toml", "--file", index, "init"], check=True)
        subprocess.run(
            [
                scripts / "index-toml",
                "--file",
                index,
                "upgrade",
                "--to",
                "1.1.0",
                "--write",
            ],
            check=True,
        )
        for command in ("index-toml", "index-toml-cli"):
            subprocess.run([scripts / command, "--file", index, "validate"], check=True)
            sync = subprocess.run(
                [
                    scripts / command,
                    "--file",
                    index,
                    "sync",
                    "--workspace-root",
                    fixture,
                    "--adapter",
                    "python",
                    "--format",
                    "json",
                ],
                text=True,
                check=False,
                capture_output=True,
            )
            report = json.loads(sync.stdout)
            if sync.returncode != 1 or report["diagnostics"] or not report["blockers"]:
                raise ValueError(
                    f"Expected unresolved membership from {command}: {report}"
                )
            for adapter in ("python", "cargo", "pnpm"):
                result = subprocess.run(
                    [
                        scripts / command,
                        "--file",
                        index,
                        "check",
                        "--workspace-root",
                        fixture,
                        "--adapter",
                        adapter,
                        "--format",
                        "json",
                    ],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                report = json.loads(result.stdout)
                if (
                    result.returncode != 1
                    or report["diagnostics"]
                    or not report["differences"]
                ):
                    raise ValueError(
                        f"Expected workspace drift from {command} and {adapter}: {report}"
                    )


if __name__ == "__main__":
    main()
