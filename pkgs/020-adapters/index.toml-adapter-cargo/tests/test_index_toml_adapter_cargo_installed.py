from pathlib import Path

from index_toml_adapter_cargo import CargoWorkspaceAdapter


def test_installed_cargo_adapter_discovers_workspace_member(tmp_path: Path) -> None:
    (tmp_path / "Cargo.toml").write_text('[workspace]\nmembers = ["core"]\n', encoding="utf-8")
    member = tmp_path / "core"
    member.mkdir()
    (member / "Cargo.toml").write_text(
        '[package]\nname = "core"\nversion = "0.1.0"\n', encoding="utf-8"
    )

    snapshot = CargoWorkspaceAdapter().discover(tmp_path)

    assert not snapshot.diagnostics
    assert [(row.identity, row.path) for row in snapshot.members] == [("core", "core")]
