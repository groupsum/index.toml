"""Forward-only conversion to the Python layout contract."""

from pathlib import Path, PurePosixPath

import tomlkit
from index_toml_contracts import LAYOUT_VERSION, IndexValidationError, loads
from index_toml_contracts.layout import level, resolve


def upgrade_layout(source: str, root: Path) -> str:
    original = loads(source)
    document = tomlkit.parse(source)
    document["schema_version"] = LAYOUT_VERSION
    errors = []
    for layer in document["layers"]:
        identifier = layer["id"]
        try:
            number = level(identifier)
        except ValueError:
            number = None
        if number != layer["order"]:
            errors.append(
                f"{identifier}: numeric directory prefix must match layer order {layer['order']}"
            )
        if "allowed_dependency_layers" in layer:
            lower = {
                row["id"] for row in original["layers"] if row["order"] < layer["order"]
            }
            if set(layer["allowed_dependency_layers"]) != lower:
                errors.append(
                    f"{identifier}: reconcile custom allowed_dependency_layers before migration"
                )
        if layer.get("same_layer_dependencies", "ordered") != "ordered":
            errors.append(f"{identifier}: incompatible same-layer policy")
        if "path" not in layer:
            paths = {
                parent.as_posix()
                for p in original["packages"]
                if p["layer"] == identifier
                for parent in PurePosixPath(p["path"]).parents
                if parent.name == identifier
            }
            if len(paths) != 1:
                errors.append(
                    f"{identifier}: declare an unambiguous layer path before migration"
                )
            else:
                layer["path"] = paths.pop()
        for key in (
            "order",
            "order_strategy",
            "same_layer_dependencies",
            "allowed_dependency_layers",
        ):
            if key in layer:
                del layer[key]
    for package in document["packages"]:
        if package.get("ecosystem", "pypi") != "pypi" or package.get(
            "dependency_exceptions"
        ):
            errors.append(
                f"{package['id']}: unsupported ecosystem or dependency exceptions"
            )
        for key in (
            "name",
            "ecosystem",
            "dependencies",
            "dependency_exceptions",
            "order_source",
        ):
            if key in package:
                del package[key]
        if package["order"] == 0:
            del package["order"]
    if errors:
        raise IndexValidationError("\n".join(errors))
    candidate = document.as_string()
    resolved = resolve(loads(candidate), root)
    for before, after in zip(original["packages"], resolved["packages"], strict=True):
        if before.get("name", after["name"]) != after["name"]:
            raise IndexValidationError(
                f"{before['id']}: declared name disagrees with manifest"
            )
        if "dependencies" in before and set(before["dependencies"]) != set(
            after["dependencies"]
        ):
            raise IndexValidationError(
                f"{before['id']}: reconcile catalog dependencies {before['dependencies']} "
                f"with {before['path']}/pyproject.toml {after['dependencies']}"
            )
    return candidate
