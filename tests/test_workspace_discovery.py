import pytest

pytestmark = pytest.mark.planned_index_feature


@pytest.mark.parametrize("adapter", ["python", "cargo", "pnpm"])
def test_discovers_only_selected_members_and_local_edges(mixed_workspace, adapter):
    root, index, cli = mixed_workspace
    result = cli("check", "--workspace-root", str(root), "--adapter", adapter, "--format", "json")
    assert result.returncode == 0, result.stderr or result.stdout

    # Each app depends on a shared member through a different manifest category.
    # Dropping the indexed edge makes discovery observable through the public CLI.
    index.update_package(f"{adapter}-app", dependencies=[])
    drift = cli("check", "--workspace-root", str(root), "--adapter", adapter, "--format", "json")
    assert drift.returncode == 1
    assert f"{adapter}-app" in drift.stdout
    assert f"{adapter}-shared" in drift.stdout
