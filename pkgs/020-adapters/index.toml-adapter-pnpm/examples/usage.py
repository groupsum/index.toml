from pathlib import Path
from tempfile import TemporaryDirectory

from index_toml_adapter_pnpm import PnpmWorkspaceAdapter

with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "package.json").write_text(
        "{\"name\":\"example\",\"private\":true}", encoding="utf-8"
    )
    (root / "pnpm-workspace.yaml").write_text("packages: []\n", encoding="utf-8")
    snapshot = PnpmWorkspaceAdapter().discover(root)
    assert not snapshot.diagnostics
    assert any(member.identity == "example" for member in snapshot.members)
