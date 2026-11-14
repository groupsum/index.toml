"""Inventory a build and verify sequential publication against its exact bytes."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from email.parser import BytesParser
from pathlib import Path
from tarfile import open as open_tar
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_sdist_filename, parse_wheel_filename

PROJECTS = (
    "index-toml-contracts", "index-toml-core", "index-toml-adapter-python",
    "index-toml-adapter-cargo", "index-toml-adapter-pnpm", "index-toml-cli", "index-toml",
)
VERSION = "0.3.0"
REQUIRES_PYTHON = ">=3.10,<3.16"
INVENTORY = "inventory.json"
CONTRACTS = {"index-toml-contracts"}
INTERNAL_DEPENDENCIES = {
    PROJECTS[0]: set(),
    **{project: CONTRACTS for project in PROJECTS[1:5]},
    PROJECTS[5]: set(PROJECTS[1:5]),
    PROJECTS[6]: {"index-toml-core", "index-toml-cli"},
}


def metadata(path):
    if path.suffix == ".whl":
        with ZipFile(path) as archive:
            record, = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
            return BytesParser().parsebytes(archive.read(record))
    with open_tar(path, "r:gz") as archive:
        record, = [name for name in archive.getnames() if name.count("/") == 1 and name.endswith("/PKG-INFO")]
        return BytesParser().parsebytes(archive.extractfile(record).read())


def inventory(directory):
    projects = {project: {} for project in PROJECTS}
    for path in sorted(directory.iterdir()):
        if path.name in {INVENTORY, ".gitignore"}:
            continue
        parser = parse_wheel_filename if path.suffix == ".whl" else parse_sdist_filename
        name, version, *_ = parser(path.name)
        if name not in projects or str(version) != VERSION:
            raise ValueError(f"Unexpected release artifact: {path.name}")
        info = metadata(path)
        if (
            canonicalize_name(info["Name"]) != name
            or info["Version"] != VERSION
            or SpecifierSet(info["Requires-Python"]) != SpecifierSet(REQUIRES_PYTHON)
        ):
            raise ValueError(f"Incorrect release metadata: {path.name}")
        requirements = [Requirement(value) for value in info.get_all("Requires-Dist", [])]
        internal = [req for req in requirements if canonicalize_name(req.name) in projects]
        if (
            {canonicalize_name(req.name) for req in internal} != INTERNAL_DEPENDENCIES[name]
            or any(req.url or not req.specifier.contains(VERSION) for req in internal)
        ):
            raise ValueError(f"Incorrect internal dependencies: {path.name}")
        projects[name][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    for project, files in projects.items():
        if len(files) != 2 or sum(name.endswith(".whl") for name in files) != 1:
            raise ValueError(f"Expected one wheel and one source archive for {project}")
    return projects


def remote_files(project):
    try:
        request = Request(
            f"https://pypi.org/pypi/{project}/{VERSION}/json", headers={"Cache-Control": "no-cache"},
        )
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
    except HTTPError as error:
        if error.code == 404:
            return {}
        raise
    if any(file["yanked"] for file in payload["urls"]):
        raise ValueError(f"PyPI reports yanked files for {project} {VERSION}")
    return {file["filename"]: file["digests"]["sha256"] for file in payload["urls"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("inventory", "stage", "verify", "smoke"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("project", choices=PROJECTS, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.operation == "smoke":
        smoke(args.directory)
        return
    projects = inventory(args.directory)
    manifest = args.directory / INVENTORY
    if args.operation == "inventory":
        manifest.write_text(json.dumps(projects, indent=2) + "\n", encoding="utf-8")
        return
    if json.loads(manifest.read_text(encoding="utf-8")) != projects:
        raise ValueError("Candidate artifacts differ from the build inventory")
    expected = projects[args.project]
    if args.operation == "verify":
        for attempt in range(24):
            actual = remote_files(args.project)
            if actual == expected:
                print(f"Verified {args.project} {VERSION} on PyPI")
                return
            if actual.keys() - expected.keys() or any(expected[name] != digest for name, digest in actual.items()):
                break
            if attempt < 23:
                time.sleep(5)
        raise ValueError(f"PyPI files differ from the candidate for {args.project}")
    for prerequisite in PROJECTS[:PROJECTS.index(args.project)]:
        if remote_files(prerequisite) != projects[prerequisite]:
            raise ValueError(f"Verify {prerequisite} {VERSION} on PyPI first")
    existing = remote_files(args.project)
    if existing.keys() - expected.keys() or any(expected[name] != digest for name, digest in existing.items()):
        raise ValueError(f"Existing PyPI files differ from the candidate for {args.project}")
    pending = expected.keys() - existing.keys()
    if not pending:
        raise ValueError(f"{args.project} {VERSION} is already published with the expected files")
    args.output.mkdir()
    for filename in sorted(pending):
        shutil.copyfile(args.directory / filename, args.output / filename)


def smoke(scripts):
    root = Path(__file__).resolve().parents[1]
    subprocess.run([
        scripts / "python", "-c",
        "from importlib.metadata import version; import sys; "
        "assert all(version(name) == '0.3.0' for name in sys.argv[1:])",
        *PROJECTS,
    ], check=True, cwd=scripts)
    with tempfile.TemporaryDirectory() as directory:
        index = Path(directory) / "index.toml"
        fixture = root / "tests/fixtures/mixed-workspace"
        subprocess.run([scripts / "index-toml", "--file", index, "init"], check=True)
        subprocess.run([
            scripts / "index-toml", "--file", index, "upgrade", "--to", "1.1.0", "--write",
        ], check=True)
        for command in ("index-toml", "index-toml-cli"):
            subprocess.run([scripts / command, "--file", index, "validate"], check=True)
            sync = subprocess.run([
                scripts / command, "--file", index, "sync", "--workspace-root",
                fixture, "--adapter", "python", "--format", "json",
            ], text=True, check=False, capture_output=True)
            report = json.loads(sync.stdout)
            if sync.returncode != 1 or report["diagnostics"] or not report["blockers"]:
                raise ValueError(f"Expected unresolved membership from {command}: {report}")
            for adapter in ("python", "cargo", "pnpm"):
                result = subprocess.run([
                    scripts / command, "--file", index, "check", "--workspace-root",
                    fixture, "--adapter", adapter, "--format", "json",
                ], text=True, capture_output=True, check=False)
                report = json.loads(result.stdout)
                if result.returncode != 1 or report["diagnostics"] or not report["differences"]:
                    raise ValueError(f"Expected workspace drift from {command} and {adapter}: {report}")


if __name__ == "__main__":
    main()
