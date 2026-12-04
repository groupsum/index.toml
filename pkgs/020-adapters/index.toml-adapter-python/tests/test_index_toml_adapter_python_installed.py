from pathlib import Path

from index_toml_adapter_python import PythonWorkspaceAdapter


def test_installed_python_adapter_omits_virtual_uv_root(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "root"\n[tool.uv]\npackage = false\n'
        '[tool.uv.workspace]\nmembers = ["packages/*"]\n',
        encoding="utf-8",
    )
    member = tmp_path / "packages" / "core"
    member.mkdir(parents=True)
    (member / "pyproject.toml").write_text('[project]\nname = "core"\n', encoding="utf-8")

    snapshot = PythonWorkspaceAdapter().discover(tmp_path)

    assert not snapshot.diagnostics
    assert [(row.identity, row.path) for row in snapshot.members] == [
        ("core", "packages/core")
    ]
