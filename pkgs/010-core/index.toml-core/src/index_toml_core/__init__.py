"""Read, validate and edit a repository's package index."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import tomlkit
from index_toml_contracts import (
    LAYOUT_VERSION,
    SCHEMA_VERSION,
    IndexValidationError,
    load,
    loads,
)
from index_toml_contracts.layout import discover, level, resolve
from portalocker import Lock

__all__ = ["IndexFile", "IndexValidationError", "load", "loads"]


class IndexFile:
    """File-backed CRUD for layers and packages, addressed by stable IDs."""

    def __init__(self, path: str | Path | None = None) -> None:
        if path is None:
            root_index = Path("index.toml")
            path = root_index if root_index.exists() else Path("pkgs/index.toml")
        self.path = Path(path).resolve()
        self._lock = Lock(f"{self.path}.lock", mode="a", timeout=10)

    def initialize(self) -> None:
        """Create an empty v1 index at an unused path."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            if self.path.exists():
                raise FileExistsError(self.path)
            self._write(f'schema_version = "{SCHEMA_VERSION}"\nlayers = []\npackages = []\n')

    def read(self) -> dict:
        return load(self.path)

    def discover(self) -> dict:
        """Compare directories even when the checkout does not match its declarations."""
        document = loads(self.path.read_text(encoding="utf-8"))
        found = discover(document, self.path.parent)
        expected = {row["path"] for row in document["packages"]}
        return {
            "discovered": sorted(found),
            "missing": sorted(expected - found.keys()),
            "unregistered": sorted(found.keys() - expected),
        }

    def resolved(self) -> dict:
        """Return the manifest-derived view of a layout index."""
        return resolve(loads(self.path.read_text(encoding="utf-8")), self.path.parent)

    def upgrade(self, target: str, *, write: bool = False) -> dict:
        """Preview or apply a forward schema upgrade to this index."""
        original = self.path.read_bytes()
        source = original.decode("utf-8")
        current = loads(source)["schema_version"]
        changed = current != target
        candidate = source
        if target == LAYOUT_VERSION:
            if changed:
                from .migration import upgrade_layout
                candidate = upgrade_layout(source, self.path.parent)
            else:
                resolve(loads(source), self.path.parent)
        elif changed:
            if (current, target) != ("1.0.0", "1.1.0"):
                raise IndexValidationError(f"Unsupported schema upgrade {current!r} -> {target!r}")
            document = tomlkit.parse(source)
            document["schema_version"] = target
            candidate = document.as_string()
            loads(candidate)
        if write:
            self._apply_if_current(original, candidate)
        return {"from": current, "to": target, "changed": changed, "written": changed and write}

    def _apply_if_current(self, original: bytes, candidate: str) -> None:
        with self._lock:
            if self.path.read_bytes() != original:
                raise IndexValidationError("Index changed while planning the update")
            parsed = loads(candidate)
            if parsed["schema_version"] == LAYOUT_VERSION:
                resolve(parsed, self.path.parent)
            if candidate.encode("utf-8") != original:
                self._write(candidate)

    def list_layers(self) -> list[dict]:
        return sorted(self.read()["layers"], key=lambda r: r["order"] if "order" in r else level(r["id"]))

    def list_packages(self, layer: str | None = None) -> list[dict]:
        index = self.read()
        orders = {row["id"]: row["order"] if "order" in row else level(row["id"]) for row in index["layers"]}
        return sorted(
            (record for record in index["packages"] if layer is None or record["layer"] == layer),
            key=lambda record: (orders[record["layer"]], record.get("order", 0), record["id"]),
        )

    def get_layer(self, identifier: str) -> dict:
        return self._get("layers", identifier)

    def get_package(self, identifier: str) -> dict:
        return self._get("packages", identifier)

    def add_layer(self, identifier: str, *, order: int | None = None, **fields) -> None:
        if order is not None:
            fields["order"] = order
        self._edit("layers", identifier, "add", fields)

    def add_package(self, identifier: str, *, layer: str, order: int = 0, path: str, **fields) -> None:
        self._edit("packages", identifier, "add", {
            "layer": layer, "order": order, "path": path, **fields,
        })

    def update_layer(self, identifier: str, **changes) -> None:
        self._edit("layers", identifier, "update", changes)

    def update_package(self, identifier: str, **changes) -> None:
        self._edit("packages", identifier, "update", changes)

    def delete_layer(self, identifier: str) -> None:
        self._edit("layers", identifier, "delete", {})

    def delete_package(self, identifier: str) -> None:
        self._edit("packages", identifier, "delete", {})

    def _get(self, collection: str, identifier: str) -> dict:
        records = self.read()[collection]
        return records[self._position(records, identifier)]

    @staticmethod
    def _position(records, identifier: str) -> int:
        for position, record in enumerate(records):
            if record["id"] == identifier:
                return position
        raise KeyError(identifier)

    def _edit(self, collection: str, identifier: str, action: str, changes: dict) -> None:
        if "id" in changes:
            raise IndexValidationError("Record IDs are immutable")
        with self._lock:
            with self.path.open(encoding="utf-8", newline="") as stream:
                original = stream.read()
            loads(original)
            document = tomlkit.parse(original)
            records = document[collection]
            if action == "add":
                if any(record["id"] == identifier for record in records):
                    raise IndexValidationError(f"Duplicate record ID {identifier!r}")
                data = {"id": identifier, **changes}
                if isinstance(records, tomlkit.items.AoT):
                    record = tomlkit.table()
                    record.update(data)
                    records.append(record)
                else:
                    record = tomlkit.inline_table()
                    record.update(data)
                    records.append(record)
            else:
                position = self._position(records, identifier)
                if action == "delete":
                    del records[position]
                    if not records and isinstance(records, tomlkit.items.AoT):
                        document[collection] = tomlkit.array()
                else:
                    record = records[position]
                    for key, value in changes.items():
                        if value is None:
                            if key not in record:
                                raise IndexValidationError(f"Cannot remove absent field {key!r}")
                            del record[key]
                        else:
                            record[key] = value
            candidate = document.as_string()
            parsed = loads(candidate)
            if parsed["schema_version"] == LAYOUT_VERSION:
                resolve(parsed, self.path.parent)
            if candidate != original:
                self._write(candidate)

    def _write(self, content: str) -> None:
        temporary = None
        try:
            with NamedTemporaryFile(
                dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp",
                mode="w", encoding="utf-8", newline="", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if self.path.exists():
                os.chmod(temporary, self.path.stat().st_mode & 0o777)
            temporary.replace(self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
