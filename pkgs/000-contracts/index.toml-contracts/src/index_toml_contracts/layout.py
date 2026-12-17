"""Validate an authored Python layout against the actual package manifests."""

import os
import re
from pathlib import Path, PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from . import (
    LAYOUT_VERSION,
    IndexValidationError,
    _validate_path,
    read_workspace_toml,
    validate,
)


def level(identifier: str) -> int:
    return int(re.split("[-_]", identifier, maxsplit=1)[0])


def validate_layout(layers: dict, packages: dict) -> None:
    levels = set()
    roots = set()
    for identifier, layer in layers.items():
        path = PurePosixPath(layer["path"])
        _validate_path(layer["path"])
        if path.name != identifier or level(identifier) in levels:
            raise IndexValidationError(
                f"Invalid layer directory or duplicate numeric layer: {identifier}"
            )
        levels.add(level(identifier))
        roots.add(path.parent)
    if len(roots) > 1:
        raise IndexValidationError("Layers must share a package root")
    paths = set()
    names = set()
    for identifier, package in packages.items():
        _validate_path(package["path"])
        path = PurePosixPath(package["path"])
        layer = layers.get(package["layer"])
        if not layer or PurePosixPath(layer["path"]) not in path.parents:
            raise IndexValidationError(
                f"{identifier}: {path} is outside declared layer {package['layer']}"
            )
        try:
            identity = canonicalize_name(identifier, validate=True)
        except ValueError as error:
            raise IndexValidationError(
                f"Invalid Python identity: {identifier}"
            ) from error
        if identity in names or path in paths:
            raise IndexValidationError(
                f"Duplicate package identity or directory: {identifier} at {path}"
            )
        names.add(identity)
        paths.add(path)


def discover(document: dict, root: Path) -> dict[str, dict]:
    """Find nested projects without following symlinks or treating the workspace root as a member."""
    root = root.resolve()
    if document["schema_version"] != LAYOUT_VERSION:
        raise IndexValidationError("Layout discovery requires schema 2.0.0")
    validate(document)
    base = (root / document["layers"][0]["path"]).parent
    if base.resolve() != base or not base.is_dir():
        raise IndexValidationError(f"Missing or linked package root {base}")
    for layer in document["layers"]:
        directory = root / layer["path"]
        if directory.resolve() != directory or not directory.is_dir():
            raise IndexValidationError(f"Missing or linked layer {layer['path']}")
    manifests = {}

    def fail(error: OSError) -> None:
        raise error

    for directory, children, files in os.walk(base, onerror=fail):
        folder = Path(directory)
        children[:] = sorted(
            name
            for name in children
            if name
            not in {
                ".git",
                ".venv",
                ".tox",
                "__pycache__",
                ".pytest_cache",
                ".uv-cache",
                ".mypy_cache",
                ".ruff_cache",
                "node_modules",
                "build",
                "dist",
            }
            and not (folder / name).is_symlink()
        )
        if folder == base or "pyproject.toml" not in files:
            continue
        manifest = folder / "pyproject.toml"
        if manifest.resolve() != manifest:
            raise IndexValidationError(f"Linked manifest {manifest}")
        try:
            manifests[folder.relative_to(root).as_posix()] = read_workspace_toml(
                manifest
            )
        except ValueError as error:
            raise IndexValidationError(f"{manifest}: {error}") from error
    return manifests


def resolve(document: dict, root: Path) -> dict:
    """Return a derived view without changing the authored catalog or any manifests."""
    if document["schema_version"] != LAYOUT_VERSION:
        validate(document)
        return document
    return resolve_manifests(document, discover(document, root))


def resolve_manifests(document: dict, manifests: dict[str, dict]) -> dict:
    """Resolve a v2 layout using the complete set of package directories from a snapshot."""
    validate(document)
    if document["schema_version"] != LAYOUT_VERSION:
        raise IndexValidationError("Expected a v2 layout")
    expected = {p["path"] for p in document["packages"]}
    missing = sorted(expected - manifests.keys())
    extra = sorted(manifests.keys() - expected)
    if missing or extra:
        raise IndexValidationError(
            f"Package layout mismatch: missing {missing}, unregistered {extra}"
        )
    packages: dict[str, dict] = {}
    for record in document["packages"]:
        path = record["path"]
        manifest = manifests[path]
        if not isinstance(manifest, dict):
            raise IndexValidationError(f"{path}/pyproject.toml: invalid document")
        project = manifest.get("project")
        name = project.get("name") if isinstance(project, dict) else None
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9._-]*[a-zA-Z0-9])?", name)
            or canonicalize_name(name) != canonicalize_name(record["id"])
        ):
            raise IndexValidationError(
                f"{path}/pyproject.toml: expected {record['id']}, found {name!r}"
            )
        packages[canonicalize_name(name)] = {
            "order": 0,
            **record,
            "name": name,
            "ecosystem": "pypi",
        }
    errors = []
    for package in packages.values():
        path = package["path"]
        project = manifests[path]["project"]
        requirements = project.get("dependencies", [])
        dynamic = project.get("dynamic", [])
        if (
            not isinstance(dynamic, list)
            or "dependencies" in dynamic
            or not isinstance(requirements, list)
        ):
            raise IndexValidationError(
                f"{path}/pyproject.toml: expected static project.dependencies"
            )
        dependencies = set()
        for raw in requirements:
            if not isinstance(raw, str):
                raise IndexValidationError(
                    f"{path}/pyproject.toml: invalid dependency {raw!r}"
                )
            try:
                name = canonicalize_name(Requirement(raw).name)
            except (ValueError, TypeError) as error:
                raise IndexValidationError(
                    f"{path}/pyproject.toml: invalid dependency {raw!r}"
                ) from error
            target = packages.get(name)
            if target is None:
                continue
            dependencies.add(target["id"])
            if package["layer"] == target["layer"]:
                allowed = target["order"] < package["order"]
            else:
                allowed = level(target["layer"]) < level(package["layer"])
            if not allowed:
                errors.append(
                    f"{path}/pyproject.toml: {package['id']} ({package['layer']}, order {package['order']})"
                    f" -> {target['id']} ({target['layer']}, order {target['order']})"
                )
        package["dependencies"] = sorted(dependencies)
    if errors:
        raise IndexValidationError(
            "Expected a lower layer or strictly lower same-layer order:\n"
            + "\n".join(errors)
        )
    return {
        **document,
        "layers": [{**row, "order": level(row["id"])} for row in document["layers"]],
        "packages": list(packages.values()),
    }
