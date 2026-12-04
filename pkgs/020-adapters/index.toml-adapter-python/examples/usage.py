from pathlib import Path
from tempfile import TemporaryDirectory

from index_toml_adapter_python import PythonWorkspaceAdapter

with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "pyproject.toml").write_text(
        "[project]\nname = \"example\"\nversion = \"0.1.0\"\n", encoding="utf-8"
    )
    snapshot = PythonWorkspaceAdapter().discover(root)
    assert not snapshot.diagnostics
    assert any(member.identity == "example" for member in snapshot.members)
