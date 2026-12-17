from pathlib import Path

import pytest
from index_toml_contracts import IndexValidationError, load, loads, schema, validate
from jsonschema import Draft202012Validator


def mixed():
    return {
        "schema_version": "1.0.0",
        "layers": [{"id": "base", "order": 0}, {"id": "app", "order": 10}],
        "packages": [
            {"id": "rust", "layer": "base", "order": 0, "path": "crates/core", "ecosystem": "cargo"},
            {"id": "python", "layer": "base", "order": 0, "path": "python/core", "ecosystem": "pypi"},
            {
                "id": "react", "layer": "app", "order": 0, "path": "web/react",
                "ecosystem": "npm", "name": "@scope/ui", "dependencies": ["rust", "python"],
            },
            {
                "id": "private", "layer": "app", "order": 20, "path": ".",
                "ecosystem": "local-toolchain", "dependencies": ["react"],
            },
        ],
    }


def test_bundled_schema_and_repository_index():
    Draft202012Validator.check_schema(schema())
    path = Path(__file__).parents[1] / "index.toml"
    from index_toml import IndexFile
    assert load(path)["schema_version"] == "2.0.0"
    index = IndexFile(path).resolved()
    assert index["schema_version"] == "2.0.0"
    assert [(layer["id"], layer["order"]) for layer in index["layers"]] == [
        ("000-contracts", 0), ("010-core", 10), ("020-adapters", 20), ("060-cli", 60), ("070-facade", 70),
    ]
    assert [(package["id"], package["layer"]) for package in index["packages"]] == [
        ("index.toml-contracts", "000-contracts"),
        ("index.toml-core", "010-core"),
        ("index.toml-adapter-cargo", "020-adapters"),
        ("index.toml-adapter-pnpm", "020-adapters"),
        ("index.toml-adapter-python", "020-adapters"),
        ("index.toml-cli", "060-cli"),
        ("index.toml", "070-facade"),
    ]
    assert all((path.parent / package["path"]).is_dir() for package in index["packages"])
    validate(mixed())


@pytest.mark.parametrize("text", [
    'schema_version = "1.0.0"\nlayers = [\n',
    "schema_version = 1\nlayers = []\npackages = []",
    "schema_version = 1.0\nlayers = []\npackages = []",
    "schema_version = true\nlayers = []\npackages = []",
    'schema_version = "1.0.0"\nlayers = []',
])
def test_rejects_invalid_document(text):
    with pytest.raises(IndexValidationError):
        loads(text)


@pytest.mark.parametrize("version", ["1", "1.0", "01.0.0", "1.0.0-rc.1", "1.0.1", "3.0.0"])
def test_rejects_unsupported_schema_versions(version):
    with pytest.raises(IndexValidationError, match=r"\$\.schema_version"):
        loads(f'schema_version = "{version}"\nlayers = []\npackages = []')


@pytest.mark.parametrize(("record", "field", "value"), [
    ("index", "metadata", {"example": {"owner": "platform"}}),
    ("layer", "same_layer_dependencies", "allowed"),
    ("package", "order_source", "explicit"),
])
def test_v1_rejects_v1_1_fields(record, field, value):
    index = mixed()
    records = {"index": index, "layer": index["layers"][0], "package": index["packages"][0]}
    records[record][field] = value
    with pytest.raises(IndexValidationError, match=field):
        validate(index)


@pytest.mark.parametrize("path", ["../pkg", "/pkg", "D:/pkg", r"a\b", "a//b", "a/./b", "a/"])
def test_rejects_invalid_paths(path):
    index = mixed()
    index["packages"][0]["path"] = path
    with pytest.raises(IndexValidationError, match="repository-relative path"):
        validate(index)


@pytest.mark.parametrize(("collection", "position", "changes", "reason"), [
    ("layers", 1, {"order": 0}, "Layer orders"),
    ("layers", 1, {"id": "base"}, "Duplicate layer ID"),
    ("layers", 1, {"allowed_dependency_layers": ["missing"]}, "Invalid allowed layer"),
    ("layers", 1, {"allowed_dependency_layers": []}, "Dependency policy"),
    ("packages", 1, {"id": "rust"}, "Duplicate package ID"),
    ("packages", 1, {"layer": "missing"}, "unknown layer"),
    ("packages", 1, {"dependencies": ["missing"]}, "Invalid dependency"),
    ("packages", 1, {"dependencies": ["python"]}, "Invalid dependency"),
    ("packages", 1, {"dependencies": ["react"]}, "Dependency policy"),
    ("packages", 3, {"order": 0}, "Dependency policy"),
    ("packages", 1, {"dependency_exceptions": ["react"]}, "excepts undeclared"),
    ("packages", 1, {"order": True}, "is not of type"),
])
def test_rejects_invalid_records(collection, position, changes, reason):
    index = mixed()
    index[collection][position].update(changes)
    with pytest.raises(IndexValidationError, match=reason):
        validate(index)


def test_dependency_overrides_and_cycles():
    index = mixed()
    index["packages"][3]["dependencies"] = []
    index["layers"][0]["allowed_dependency_layers"] = ["app"]
    index["packages"][0]["dependencies"] = ["private"]
    validate(index)
    index["packages"][1].update(dependencies=["rust"], dependency_exceptions=["rust"])
    validate(index)
    index["packages"][3]["dependencies"] = ["react"]
    with pytest.raises(IndexValidationError, match="dependency cycle"):
        validate(index)
