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


SCHEMA_VERSION = "1.0.0"
LAYOUT_VERSION = "2.0.0"
_SCHEMA_FILES = {
    LAYOUT_VERSION: "index-v2.schema.json",
    SCHEMA_VERSION: "index-v1.schema.json",
    "1.1.0": "index-v1.1.schema.json",
}


def schema(version: str = SCHEMA_VERSION) -> dict:
    """Return a fresh copy of the bundled JSON Schema."""
    if version not in _SCHEMA_FILES:
        raise IndexValidationError(f"$.schema_version: unsupported version {version!r}")
    return json.loads(files(__package__).joinpath(_SCHEMA_FILES[version]).read_text(
        encoding="utf-8"
    ))


# JSON Schema normally treats integral floats as integers. TOML distinguishes them.
_TomlValidator = validators.extend(
    Draft202012Validator,
    type_checker=Draft202012Validator.TYPE_CHECKER.redefine(
        "integer", lambda checker, value: type(value) is int
    ),
)
_VALIDATORS = {version: _TomlValidator(schema(version)) for version in _SCHEMA_FILES}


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
        source_layer = layers[package["layer"]]
        same_layer_orders = []
        if exceptions - dependencies:
            raise IndexValidationError(f"Package {identifier!r} excepts undeclared dependencies")
        for dependency in dependencies:
            if dependency == identifier or dependency not in packages:
                raise IndexValidationError(f"Invalid dependency {identifier!r} -> {dependency!r}")
            target = packages[dependency]
            if package["layer"] == target["layer"]:
                same_layer_orders.append(target["order"])
            if dependency in exceptions:
                continue
            target_layer = layers[target["layer"]]
            allowed = source_layer.get("allowed_dependency_layers")
            if package["layer"] == target["layer"]:
                mode = source_layer.get("same_layer_dependencies", "ordered")
                permitted = mode == "allowed" or (
                    mode == "ordered" and target["order"] < package["order"]
                )
            elif allowed is None:
                permitted = target_layer["order"] < source_layer["order"]
            else:
                permitted = target["layer"] in allowed
            if not permitted:
                raise IndexValidationError(f"Dependency policy rejects {identifier!r} -> {dependency!r}")
        if source_layer.get("order_strategy") == "dependency_depth":
            expected = max(same_layer_orders, default=-1) + 1
            if package["order"] != expected:
                raise IndexValidationError(f"Package {identifier!r} must have dependency depth order {expected}")
            if package.get("order_source") == "explicit":
                raise IndexValidationError(f"Package {identifier!r} cannot override dependency depth order")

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
    version = index.get("schema_version") if isinstance(index, dict) else None
    if not isinstance(version, str) or version not in _VALIDATORS:
        raise IndexValidationError(f"$.schema_version: unsupported version {version!r}")
    error = next(_VALIDATORS[version].iter_errors(index), None)
    if error is not None:
        raise IndexValidationError(f"{error.json_path}: {error.message}")

    layers = _by_id(index["layers"], "layer")
    packages = _by_id(index["packages"], "package")
    if version == LAYOUT_VERSION:
        from .layout import validate_layout
        validate_layout(layers, packages)
    else:
        if len({layer["order"] for layer in layers.values()}) != len(layers):
            raise IndexValidationError("Layer orders must be unique")
        for identifier, layer in layers.items():
            if "path" in layer:
                _validate_path(layer["path"])
            for target in layer.get("allowed_dependency_layers", []):
                if target == identifier or target not in layers:
                    raise IndexValidationError(f"Invalid allowed layer {identifier!r} -> {target!r}")
        _validate_packages(layers, packages)
    for identifier, group in _by_id(index.get("groups", []), "group").items():
        unknown = set(group["packages"]) - packages.keys()
        if unknown:
            raise IndexValidationError(f"Group {identifier!r} references unknown packages {sorted(unknown)!r}")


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
        document = loads(Path(path).read_text(encoding="utf-8"))
        if document["schema_version"] == LAYOUT_VERSION:
            from .layout import resolve
            resolve(document, Path(path).resolve().parent)
        return document
    except UnicodeDecodeError as error:
        raise IndexValidationError("Index must be UTF-8") from error
