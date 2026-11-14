import json
import shutil
from pathlib import Path

from index_toml_adapter_pnpm import PnpmWorkspaceAdapter

FIXTURE = Path(__file__).parent / "fixtures/mixed-workspace"


def test_scoped_alias_and_relative_references(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE, root)
    manifest = root / "web/app/package.json"
    member = json.loads(manifest.read_text(encoding="utf-8"))
    member["dependencies"] = {
        "alias": "workspace:@example/shared@*",
        "local": "workspace:../shared",
        "linked": "link:../shared",
        "@example/excluded": "^0.1.0",
    }
    manifest.write_text(json.dumps(member), encoding="utf-8")
    adapter = PnpmWorkspaceAdapter()
    snapshot = adapter.discover(root)
    assert not snapshot.diagnostics
    assert len(snapshot.dependencies) == 4
    assert {edge.target for edge in snapshot.dependencies} == {"web/shared"}
    member["dependencies"]["bad"] = "workspace:../excluded"
    manifest.write_text(json.dumps(member), encoding="utf-8")
    diagnostic, = adapter.discover(root).diagnostics
    assert diagnostic.manifest == "web/app/package.json"
    assert "bad" in diagnostic.message
