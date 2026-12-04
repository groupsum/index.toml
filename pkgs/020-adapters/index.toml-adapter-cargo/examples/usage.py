from pathlib import Path
from tempfile import TemporaryDirectory

from index_toml_adapter_cargo import CargoWorkspaceAdapter

with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "Cargo.toml").write_text(
        "[package]\nname = \"example\"\nversion = \"0.1.0\"\n", encoding="utf-8"
    )
    snapshot = CargoWorkspaceAdapter().discover(root)
    assert not snapshot.diagnostics
    assert any(member.identity == "example" for member in snapshot.members)
