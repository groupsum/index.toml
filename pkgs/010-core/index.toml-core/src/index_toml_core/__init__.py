"""Read, validate and edit a repository's package index."""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import tomlkit
from index_toml_contracts import SCHEMA_VERSION, IndexValidationError, load, loads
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

    def upgrade(self, target: str, *, write: bool = False) -> dict:
        """Preview or apply a forward schema upgrade to this index."""
        original = self.path.read_bytes()
        source = original.decode("utf-8")
        current = loads(source)["schema_version"]
        changed = current != target
        if changed:
            if (current, target) != ("1.0.0", "1.1.0"):
                raise IndexValidationError(f"Unsupported schema upgrade {current!r} -> {target!r}")
            document = tomlkit.parse(source)
            document["schema_version"] = target
            candidate = document.as_string()
            loads(candidate)
        if write:
            self._apply_if_current(original, candidate if changed else source)
        return {"from": current, "to": target, "changed": changed, "written": changed and write}

    def _apply_if_current(self, original: bytes, candidate: str) -> None:
        with self._lock:
            if self.path.read_bytes() != original:
                raise IndexValidationError("Index changed while planning the update")
            if candidate.encode("utf-8") != original:
                self._write(candidate)

    def list_layers(self) -> list[dict]:
        return sorted(self.read()["layers"], key=lambda record: record["order"])

    def list_packages(self, layer: str | None = None) -> list[dict]:
        index = self.read()
        orders = {record["id"]: record["order"] for record in index["layers"]}
        return sorted(
            (record for record in index["packages"] if layer is None or record["layer"] == layer),
            key=lambda record: (orders[record["layer"]], record["order"], record["id"]),
        )

    def get_layer(self, identifier: str) -> dict:
        return self._get("layers", identifier)

    def get_package(self, identifier: str) -> dict:
        return self._get("packages", identifier)

    def add_layer(self, identifier: str, *, order: int, **fields) -> None:
        self._edit("layers", identifier, "add", {"order": order, **fields})

    def add_package(self, identifier: str, *, layer: str, order: int, path: str, **fields) -> None:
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
            loads(candidate)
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
