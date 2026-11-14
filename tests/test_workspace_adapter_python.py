import shutil
from pathlib import Path

from index_toml_adapter_python import PythonWorkspaceAdapter

FIXTURE = Path(__file__).parent / "fixtures/mixed-workspace"


def test_inherited_sources_and_member_override(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE, root)
    (root / "pyproject.toml").write_text(
        '[tool.uv.workspace]\nmembers = ["python/app", "python/shared"]\n'
        '[tool.uv.sources]\nShared = { path = "python/shared" }\n',
        encoding="utf-8",
    )
    member = root / "python/app/pyproject.toml"
    base = '[project]\nname = "py-app"\n[project.optional-dependencies]\nui = ["Shared"]\n'
    member.write_text(base, encoding="utf-8")
    adapter = PythonWorkspaceAdapter()
    snapshot = adapter.discover(root)
    assert not snapshot.diagnostics
    assert [(edge.target, edge.category) for edge in snapshot.dependencies] == [("python/shared", "extra:ui")]
    member.write_text(base + '[tool.uv.sources]\nshared = { index = "mirror" }\n', encoding="utf-8")
    assert adapter.discover(root).dependencies == ()
