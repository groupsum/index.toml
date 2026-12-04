from pathlib import Path

from index_toml_adapter_pnpm import PnpmWorkspaceAdapter


def test_installed_pnpm_adapter_applies_workspace_glob(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text('{"name":"root","private":true}', encoding="utf-8")
    (tmp_path / "pnpm-workspace.yaml").write_text('packages: ["packages/*"]\n', encoding="utf-8")
    member = tmp_path / "packages" / "core"
    member.mkdir(parents=True)
    (member / "package.json").write_text('{"name":"@example/core"}', encoding="utf-8")

    snapshot = PnpmWorkspaceAdapter().discover(tmp_path)

    assert not snapshot.diagnostics
    assert ("@example/core", "packages/core") in {
        (row.identity, row.path) for row in snapshot.members
    }
