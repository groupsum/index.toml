"""Portable package index schema and validation."""

import json
import sys
from graphlib import CycleError, TopologicalSorter
from importlib.resources import files
from pathlib import Path

from jsonschema import Draft202012Validator, validators

from .workspace import (
    WorkspaceAdapter as WorkspaceAdapter,
    WorkspaceDependency as WorkspaceDependency,
    WorkspaceDiagnostic as WorkspaceDiagnostic,
    WorkspaceMember as WorkspaceMember,
    WorkspaceSnapshot as WorkspaceSnapshot,
)

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


class IndexValidationError(ValueError):
    """The document violates the index contract."""


def read_workspace_toml(path: Path) -> dict:
    """Decode a workspace manifest without applying the package index schema."""
    return tomllib.loads(path.read_bytes().decode("utf-8"))


def schema() -> dict:
    """Return a fresh copy of the bundled JSON Schema."""
    return json.loads(files(__package__).joinpath("index-v1.schema.json").read_text(
        encoding="utf-8"
    ))


# JSON Schema normally treats integral floats as integers. TOML distinguishes them.
_TomlValidator = validators.extend(
    Draft202012Validator,
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
        "integer", lambda checker, value: type(value) is int
    ),
)
_validator = _TomlValidator(schema())
SCHEMA_VERSION = _validator.schema["properties"]["schema_version"]["const"]


def _by_id(records: list[dict], kind: str) -> dict[str, dict]:
    by_id = {}
    for record in records:
        identifier = record["id"]
        if identifier in by_id:
            raise IndexValidationError(f"Duplicate {kind} ID {identifier!r}")
        by_id[identifier] = record
    return by_id


def _validate_path(path: str) -> None:
    if path == ".":
        return
    invalid = '\\:<>|"?' + chr(42)
    if any(char in invalid or ord(char) < 32 for char in path) or any(
        part in ("", ".", "..") or part.endswith((".", " ")) for part in path.split("/")
    ):
        raise IndexValidationError(f"Invalid repository-relative path {path!r}")


def _validate_packages(layers: dict[str, dict], packages: dict[str, dict]) -> None:
    for identifier, package in packages.items():
        _validate_path(package["path"])
        if package["layer"] not in layers:
            raise IndexValidationError(f"Package {identifier!r} references an unknown layer")
        dependencies = set(package.get("dependencies", []))
        exceptions = set(package.get("dependency_exceptions", []))
        if exceptions - dependencies:
            raise IndexValidationError(f"Package {identifier!r} excepts undeclared dependencies")
        for dependency in dependencies:
            if dependency == identifier or dependency not in packages:
                raise IndexValidationError(f"Invalid dependency {identifier!r} -> {dependency!r}")
            if dependency in exceptions:
                continue
            target = packages[dependency]
            source_layer = layers[package["layer"]]
            target_layer = layers[target["layer"]]
            allowed = source_layer.get("allowed_dependency_layers")
            if package["layer"] == target["layer"]:
                permitted = target["order"] < package["order"]
            elif allowed is None:
                permitted = target_layer["order"] < source_layer["order"]
            else:
                permitted = target["layer"] in allowed
            if not permitted:
                raise IndexValidationError(f"Dependency policy rejects {identifier!r} -> {dependency!r}")

    graph = TopologicalSorter({
        identifier: package.get("dependencies", [])
        for identifier, package in packages.items()
    })
    try:
        graph.prepare()
    except CycleError as error:
        raise IndexValidationError(f"Package dependency cycle: {' -> '.join(error.args[1])}") from error


def validate(index: dict) -> None:
    """Validate the decoded TOML structure, references, paths and dependency graph."""
    error = next(_validator.iter_errors(index), None)
    if error is not None:
        raise IndexValidationError(f"{error.json_path}: {error.message}")

    layers = _by_id(index["layers"], "layer")
    packages = _by_id(index["packages"], "package")
    if len({layer["order"] for layer in layers.values()}) != len(layers):
        raise IndexValidationError("Layer orders must be unique")
    for identifier, layer in layers.items():
        for target in layer.get("allowed_dependency_layers", []):
            if target == identifier or target not in layers:
                raise IndexValidationError(f"Invalid allowed layer {identifier!r} -> {target!r}")
    _validate_packages(layers, packages)


def loads(source: str) -> dict:
    """Parse and validate an index from TOML text."""
    try:
        index = tomllib.loads(source)
    except tomllib.TOMLDecodeError as error:
        raise IndexValidationError(f"Invalid TOML: {error}") from error
    validate(index)
    return index


def load(path: str | Path) -> dict:
    """Read, parse and validate an index from disk."""
    try:
        return loads(Path(path).read_text(encoding="utf-8"))
    except UnicodeDecodeError as error:
        raise IndexValidationError("Index must be UTF-8") from error
