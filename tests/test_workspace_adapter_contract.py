from pathlib import Path

import pytest
from index_toml_adapter_cargo import CargoWorkspaceAdapter
from index_toml_adapter_pnpm import PnpmWorkspaceAdapter
from index_toml_adapter_python import PythonWorkspaceAdapter
from index_toml_contracts import WorkspaceAdapter

FIXTURE = Path(__file__).parent / "fixtures/mixed-workspace"


@pytest.mark.parametrize(("adapter_type", "category", "member_count"), [
    (PythonWorkspaceAdapter, "runtime", 2),
    (CargoWorkspaceAdapter, "build-dependencies", 2),
    (PnpmWorkspaceAdapter, "devDependencies", 3),
])
def test_adapter_snapshot_contract(adapter_type, category, member_count, tmp_path):
    adapter: WorkspaceAdapter = adapter_type()
    snapshot = adapter.discover(FIXTURE)
    assert snapshot == adapter.discover(FIXTURE)
    assert not snapshot.diagnostics
    assert len(snapshot.members) == member_count
    paths = {member.path for member in snapshot.members}
    assert len(paths) == member_count
    assert all((FIXTURE / member.manifest).is_file() for member in snapshot.members)
    assert len(snapshot.dependencies) == 1
    edge = snapshot.dependencies[0]
    assert edge.category == category
    assert {edge.source, edge.target} <= paths
    assert (FIXTURE / edge.manifest).is_file()
    assert adapter.discover(tmp_path).diagnostics


@pytest.mark.parametrize(("adapter_type", "manifest", "invalid"), [
    (PythonWorkspaceAdapter, "pyproject.toml", "[project"),
    (CargoWorkspaceAdapter, "Cargo.toml", "[workspace"),
    (PnpmWorkspaceAdapter, "pnpm-workspace.yaml", "packages: ["),
])
def test_malformed_root_manifest_is_diagnosed(adapter_type, manifest, invalid, tmp_path):
    (tmp_path / manifest).write_text(invalid, encoding="utf-8")
    snapshot = adapter_type().discover(tmp_path)
    assert not snapshot.members
    diagnostic, = snapshot.diagnostics
    assert diagnostic.manifest == manifest
