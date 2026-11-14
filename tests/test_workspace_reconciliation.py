from index_toml import IndexFile, check_workspace
from index_toml_contracts import WorkspaceMember, WorkspaceSnapshot


class FakeAdapter:
    name = "fake"
    ecosystem = "pypi"

    @staticmethod
    def normalize_name(name):
        return name.lower()

    def discover(self, root):
        return WorkspaceSnapshot(members=(
            WorkspaceMember("renamed", "renamed", "existing", "existing/pyproject.toml"),
            WorkspaceMember("original", "original", "moved", "moved/pyproject.toml"),
        ))


def test_conflicting_name_and_path_are_ambiguous(tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    index.add_layer("base", order=0)
    index.add_package("original", layer="base", order=0, path="existing", ecosystem="pypi")
    index.add_package("foreign", layer="base", order=0, path="moved", ecosystem="cargo")
    result = check_workspace(index, tmp_path, FakeAdapter())
    assert not result.ok
    difference, = result.differences
    assert difference.code == "ambiguous_match"
    assert difference.package_id == "original"
    assert not result.matches


def test_foreign_ecosystem_records_and_edges_are_outside_comparison(tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    index.add_layer("base", order=0)
    index.add_package("foreign", layer="base", order=0, path="existing", ecosystem="cargo")
    index.add_package(
        "python-existing", layer="base", order=1, path="existing",
        ecosystem="pypi", name="renamed", dependencies=["foreign"],
    )
    index.add_package(
        "python-moved", layer="base", order=1, path="moved", ecosystem="pypi", name="original",
    )
    result = check_workspace(index, tmp_path, FakeAdapter())
    assert result.ok
    assert [identifier for identifier, _ in result.matches] == ["python-existing", "python-moved"]
