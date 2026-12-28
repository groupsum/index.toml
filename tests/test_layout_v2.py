"""The index declares placement and local precedence. Manifests declare edges."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from index_toml import IndexFile, IndexValidationError, load, loads
from index_toml_adapter_python import PythonWorkspaceAdapter
from index_toml_contracts import schema
from jsonschema import Draft202012Validator


def manifest(
    root: Path,
    path: str,
    name: str,
    dependencies: list[str],
    optional: dict[str, list[str]] | None = None,
) -> Path:
    file = root / path / "pyproject.toml"
    file.parent.mkdir(parents=True, exist_ok=True)
    optional_table = ""
    if optional:
        rows = "".join(f"{group}={json.dumps(deps)}\n" for group, deps in optional.items())
        optional_table = f"\n[project.optional-dependencies]\n{rows}"
    file.write_text(
        f'[project]\nname="{name}"\ndependencies={json.dumps(dependencies)}\n{optional_table}',
        encoding="utf8",
    )
    return file


@pytest.fixture
def layout(tmp_path: Path) -> IndexFile:
    index = IndexFile(tmp_path / "index.toml")
    index.path.write_text(
        """# keep this
schema_version = "1.1.0"

[[layers]]
id = "20-base"
order = 20

[[layers]]
id = "40-services"
order = 40
path = "pkgs/40-services"

[[packages]]
id = "a-base"
path = "pkgs/20-base/a"
layer = "20-base"
order = 99
ecosystem = "pypi"
name = "a_base"

[[packages]]
id = "b"
path = "pkgs/40-services/group/b"
layer = "40-services"
order = 0
dependencies = ["a-base"]

[[packages]]
id = "c"
path = "pkgs/40-services/c"
layer = "40-services"
order = 5
[packages.metadata.example]
role = "consumer"
""",
        encoding="utf8",
    )
    manifest(tmp_path, "pkgs/20-base/a", "a_base", [])
    manifest(tmp_path, "pkgs/40-services/group/b", "b", ["A.Base>=1", "foreign"])
    manifest(tmp_path, "pkgs/40-services/c", "c", ["b[extra]; python_version < '3.0'"])
    return index


def test_python_layout_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, run_index_cli: Callable
) -> None:
    repository = Path(__file__).resolve().parents[1]
    example = Path("examples/python-layout-v2")
    workspace = tmp_path / example.name
    shutil.copytree(repository / example, workspace)
    monkeypatch.chdir(workspace)
    index = Path("index.toml")

    result = run_index_cli(index, "validate")
    assert result.returncode == 0, result.stderr

    result = run_index_cli(index, "discover")
    assert result.returncode == 0, result.stderr
    discovery = json.loads(result.stdout)
    assert set(discovery["discovered"]) == {"pkgs/10-base/demo-base", "pkgs/20-app/demo-app"}
    assert discovery["missing"] == discovery["unregistered"] == []

    result = run_index_cli(index, "resolve")
    assert result.returncode == 0, result.stderr
    assert {row["id"]: row["dependencies"] for row in json.loads(result.stdout)["packages"]} == {
        "demo-app": ["demo-base"],
        "demo-base": [],
    }

    result = run_index_cli(index, "check", "--workspace-root", ".", "--adapter", "python")
    assert result.returncode == 0, result.stderr + result.stdout

    inventory = PythonWorkspaceAdapter().discover(repository)
    assert not inventory.diagnostics
    assert all(not Path(member.path).is_relative_to(example) for member in inventory.members)


def test_upgrade_and_resolve(layout: IndexFile, run_index_cli: Callable) -> None:
    Draft202012Validator.check_schema(schema("2.0.0"))
    old = layout.path.read_bytes()
    args = ("upgrade", "--to", "2.0.0")
    result = run_index_cli(layout.path, *args)
    assert result.returncode == 0, result.stderr
    assert layout.path.read_bytes() == old
    result = run_index_cli(layout.path, *args, "--write")
    assert result.returncode == 0, result.stderr
    new = layout.path.read_bytes()
    assert b"# keep this" in new and b"dependencies" not in new
    assert "name" not in layout.get_package("a-base")
    assert all("order" not in row for row in layout.list_layers())
    assert layout.get_package("b")["order"] == 0
    assert all(row["ecosystem"] == "pypi" for row in layout.list_packages())
    assert layout.list_packages()[-1]["metadata"]["example"]["role"] == "consumer"
    result = run_index_cli(layout.path, "resolve")
    assert result.returncode == 0, result.stderr
    rows = json.loads(result.stdout)["packages"]
    assert [row["order"] for row in rows] == [99, 0, 5]
    assert [row["dependencies"] for row in rows] == [[], ["a-base"], ["b"]]
    assert not layout.upgrade("2.0.0", write=True)["changed"]
    assert new == layout.path.read_bytes()
    assert (
        run_index_cli(
            layout.path,
            "sync",
            "--adapter",
            "python",
            "--workspace-root",
            str(layout.path.parent),
            "--write",
        ).returncode
        == 1
    )
    assert layout.path.read_bytes() == new


def test_optional_dependencies_do_not_create_a_layer_edge(layout: IndexFile) -> None:
    layout.upgrade("2.0.0", write=True)
    root = layout.path.parent
    manifest(root, "pkgs/20-base/a", "a_base", [], optional={"dev": ["b"]})
    assert layout.read()["schema_version"] == "2.0.0"
    assert layout.resolved()["packages"][0]["dependencies"] == []
    manifest(root, "pkgs/20-base/a", "a_base", ["b"])
    with pytest.raises(IndexValidationError, match="lower layer") as error:
        load(layout.path)
    assert "a-base (20-base" in str(error.value) and "-> b (40-services" in str(error.value)


@pytest.mark.parametrize(
    ("path", "name", "dep"),
    [
        ("20-base/a", "a_base", "b"),
        ("40-services/group/b", "b", "c"),
        ("40-services/c", "c", "c"),
    ],
)
def test_manifest_only_regression(
    layout: IndexFile, path: str, name: str, dep: str
) -> None:
    layout.upgrade("2.0.0", write=True)
    manifest(layout.path.parent, "pkgs/" + path, name, [dep])
    with pytest.raises(IndexValidationError, match="lower layer"):
        load(layout.path)


@pytest.mark.parametrize("order", [0, -1, 1.5, True])
def test_invalid_order_cannot_be_saved(layout: IndexFile, order: object) -> None:
    layout.upgrade("2.0.0", write=True)
    original = layout.path.read_bytes()
    with pytest.raises(IndexValidationError):
        layout.update_package("c", order=order)
    assert layout.path.read_bytes() == original


@pytest.mark.parametrize("ignored", [".venv", "build", "dist", "node_modules", "__pycache__"])
def test_layout_discovery_ignores_generated_directories(layout: IndexFile, ignored: str) -> None:
    layout.upgrade("2.0.0", write=True)
    path = f"pkgs/40-services/{ignored}/nested"
    manifest(layout.path.parent, path, "ignored", [])
    report = layout.discover()
    assert path not in report["discovered"]
    assert path not in report["missing"] and path not in report["unregistered"]


def test_layout_discovery_reports_an_ordinary_nested_project(layout: IndexFile) -> None:
    layout.upgrade("2.0.0", write=True)
    path = "pkgs/40-services/nested/control"
    manifest(layout.path.parent, path, "control", [])
    report = layout.discover()
    assert path in report["discovered"] and path in report["unregistered"]


def test_layout_drift_is_discovered_not_adopted(
    layout: IndexFile, run_index_cli: Callable
) -> None:
    layout.upgrade("2.0.0", write=True)
    root = layout.path.parent
    before = layout.path.read_bytes()
    (root / "pkgs/40-services/c").rename(root / "pkgs/20-base/c")
    report = run_index_cli(layout.path, "discover")
    assert report.returncode == 0, report.stderr
    assert json.loads(report.stdout)["missing"] == ["pkgs/40-services/c"]
    assert json.loads(report.stdout)["unregistered"] == ["pkgs/20-base/c"]
    assert run_index_cli(layout.path, "validate").returncode == 1
    assert layout.path.read_bytes() == before


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('dependencies = ["a-base"]', "dependencies = []"),
        ("order = 20", "order = 10"),
        ("order = 40", "order = 40\nallowed_dependency_layers = []"),
        ("order = 5", "order = 0"),
        ('id = "b"', 'id = "other"'),
    ],
)
def test_migration_conflicts_are_atomic(layout: IndexFile, old: str, new: str) -> None:
    layout.path.write_text(layout.path.read_text().replace(old, new))
    before = layout.path.read_bytes()
    with pytest.raises(IndexValidationError):
        layout.upgrade("2.0.0", write=True)
    assert layout.path.read_bytes() == before


def test_no_duplicate_policy(layout: IndexFile) -> None:
    layout.upgrade("2.0.0", write=True)
    text = layout.path.read_text()
    for field in ["dependencies = []", 'order_strategy = "explicit"', "order = 20"]:
        with pytest.raises(IndexValidationError):
            loads(text.replace('id = "20-base"', f'id = "20-base"\n{field}'))
    with pytest.raises(IndexValidationError):
        loads(text.replace('id = "c"', 'id = "c"\ndependencies = []'))
    with pytest.raises(IndexValidationError, match="outside declared layer"):
        loads(text.replace("pkgs/40-services/c", "pkgs/20-base/c"))


def test_v1_inline_upgrade_preserves_crlf_and_numeric_order(tmp_path: Path) -> None:
    index = IndexFile(tmp_path / "index.toml")
    source = """schema_version = "1.0.0"
layers = [{id="2-base", order=2}, {id="10-app", order=10}]
packages = [
    {id="app", layer="10-app", order=0, path="pkgs/10-app/app", dependencies=["base"]},
    {id="base", layer="2-base", order=99, path="pkgs/2-base/base"},
]
"""
    index.path.write_bytes(source.replace("\n", "\r\n").encode())
    manifest(tmp_path, "pkgs/2-base/base", "base", [])
    manifest(tmp_path, "pkgs/10-app/app", "app", ["base"])
    index.upgrade("2.0.0", write=True)
    assert b"\r\n" in index.path.read_bytes()
    assert [p["id"] for p in index.list_packages()] == ["base", "app"]
    assert index.resolved()["packages"][0]["dependencies"] == ["base"]


def test_manifest_identity_and_dynamic_dependencies(layout: IndexFile) -> None:
    layout.upgrade("2.0.0", write=True)
    file = manifest(layout.path.parent, "pkgs/40-services/c", "different", [])
    with pytest.raises(IndexValidationError, match="expected c"):
        layout.read()
    file.write_text('[project]\nname="c"\ndynamic=["dependencies"]\n')
    with pytest.raises(IndexValidationError, match="static project.dependencies"):
        layout.read()


def test_missing_layer_and_duplicate_numeric_prefix(layout: IndexFile) -> None:
    layout.upgrade("2.0.0", write=True)
    source = layout.path.read_text()
    with pytest.raises(IndexValidationError, match="duplicate numeric layer"):
        loads(source.replace("40-services", "020-services"))
    with pytest.raises(IndexValidationError, match="Missing or linked layer"):
        layout.add_layer("60-empty", path="pkgs/60-empty")
    assert layout.path.read_text() == source


def test_snapshot_resolver_has_no_checkout_dependency(layout: IndexFile) -> None:
    from index_toml_contracts.layout import discover, resolve_manifests

    layout.upgrade("2.0.0", write=True)
    document = layout.read()
    manifests = discover(document, layout.path.parent)
    assert resolve_manifests(document, manifests) == layout.resolved()
    manifests["pkgs/20-base/a"]["project"]["dependencies"] = ["c"]
    with pytest.raises(IndexValidationError, match="lower layer"):
        resolve_manifests(document, manifests)


@pytest.mark.parametrize("field", ["id", "layer", "order", "path", "ecosystem"])
def test_required_package_fields(layout: IndexFile, field: str) -> None:
    from index_toml_contracts import validate

    layout.upgrade("2.0.0", write=True)
    document = layout.read()
    package = document["packages"][1]
    assert set(package) == {"id", "layer", "order", "path", "ecosystem"}
    del package[field]
    with pytest.raises(IndexValidationError):
        validate(document)


@pytest.mark.parametrize("change", [{"ecosystem": "npm"}, {"name": "b"}, {"dependencies": []}])
def test_reject_wrong_ecosystem_and_manifest_fields(layout: IndexFile, change: dict) -> None:
    layout.upgrade("2.0.0", write=True)
    before = layout.path.read_bytes()
    with pytest.raises(IndexValidationError):
        layout.update_package("b", **change)
    assert layout.path.read_bytes() == before
