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


def test_discovers_ordinary_pnpm_globs_without_changing_the_python_floor(tmp_path):
    workspace = tmp_path / "pnpm-workspace.yaml"
    workspace.write_text(
        "packages:\n"
        "  - 'packages/{alpha,beta}/**/feature-@(client|server)-*stable*release*'\n"
        "  - '!packages/beta/**/feature-server-*'\n",
        encoding="utf-8",
    )

    packages = {
        "packages/alpha/feature-client-stable-release": "alpha-client",
        "packages/alpha/team/feature-server-stable-mid-release": "alpha-server",
        "packages/beta/feature-client-prestable-release": "beta-client",
        "packages/beta/team/feature-server-stable-release": "excluded-server",
        "packages/alpha/team/feature-worker-stable-release": "different-extglob",
        "packages/gamma/feature-client-stable-release": "different-brace",
    }
    for package_path, name in packages.items():
        path = tmp_path / package_path
        path.mkdir(parents=True)
        (path / "package.json").write_text(json.dumps({"name": name}), encoding="utf-8")

    snapshot = PnpmWorkspaceAdapter().discover(tmp_path)
    assert not snapshot.diagnostics
    assert {member.name for member in snapshot.members} == {
        "alpha-client", "alpha-server", "beta-client",
    }
