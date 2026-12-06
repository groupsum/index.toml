import pytest
from index_toml.cli import main

def test_sync_preview_apply_and_repeat(mixed_workspace):
    root, index, cli = mixed_workspace
    upgrade = cli("upgrade", "--to", "1.1.0", "--write")
    assert upgrade.returncode == 0, upgrade.stderr
    with index.path.open("a", encoding="utf-8") as stream:
        stream.write('\n[[groups]]\nid = "runtime"\nkind = "domain"\npackages = ["python-app"]\n')
    index.update_layer(
        "base", allowed_dependency_layers=[], metadata={"architecture": {"owner": "platform"}},
    )
    index.update_package(
        "python-shared", path="python/old", description="Hand-authored",
        metadata={"architecture": {"owner": "platform"}},
    )
    index.update_package("python-app", order=9, dependencies=[])
    expected = index.read()
    for package in expected["packages"]:
        if package["id"] == "python-shared":
            package["path"] = "python/shared"
        elif package["id"] == "python-app":
            package["dependencies"] = ["python-shared"]
    original = index.path.read_bytes()
    args = ("sync", "--workspace-root", str(root), "--adapter", "python")
    preview = cli(*args)
    assert preview.returncode == 0, preview.stderr or preview.stdout
    assert "python-shared" in preview.stdout
    assert preview.stdout == cli(*args).stdout
    assert index.path.read_bytes() == original

    applied = cli(*args, "--write")
    assert applied.returncode == 0, applied.stderr or applied.stdout
    actual = index.read()
    assert sorted(actual.pop("packages"), key=lambda row: row["id"]) == sorted(
        expected.pop("packages"), key=lambda row: row["id"]
    )
    assert actual == expected
    applied_bytes = index.path.read_bytes()
    assert cli(*args, "--write").returncode == 0
    assert index.path.read_bytes() == applied_bytes


@pytest.mark.parametrize("adapter", ["cargo", "pnpm"])
def test_sync_updates_other_builtin_adapters(mixed_workspace, adapter):
    root, index, cli = mixed_workspace
    index.update_package(f"{adapter}-shared", path=f"{adapter}/old")
    args = ("sync", "--workspace-root", str(root), "--adapter", adapter, "--format", "json")
    assert cli(*args).returncode == 0
    assert index.get_package(f"{adapter}-shared")["path"] == f"{adapter}/old"
    assert cli(*args, "--write").returncode == 0
    assert index.get_package(f"{adapter}-shared")["path"] in {"rust/shared", "web/shared"}


def test_cargo_sync_respects_production_dependency_projection(mixed_workspace):
    root, index, cli = mixed_workspace
    manifest = root / "rust/app/Cargo.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        "[build-dependencies]", "[dev-dependencies]",
    ), encoding="utf-8")
    args = ("sync", "--workspace-root", str(root), "--adapter", "cargo")
    assert cli(*args, "--write", "--dependency-category", "typo").returncode == 1
    assert index.get_package("cargo-app")["dependencies"] == ["cargo-shared"]
    result = cli(*args, "--write", "--dependency-category", "dependencies",
                 "--dependency-category", "build-dependencies")
    assert result.returncode == 0, result.stderr
    assert index.get_package("cargo-app")["dependencies"] == []
    assert cli(*args, "--write").returncode == 0
    assert index.get_package("cargo-app")["dependencies"] == ["cargo-shared"]


def test_sync_recalculates_dependency_depth(mixed_workspace):
    root, index, cli = mixed_workspace
    index.upgrade("1.1.0", write=True)
    index.update_layer("base", order_strategy="dependency_depth")
    manifest = root / "rust/app/Cargo.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        "[build-dependencies]", "[dev-dependencies]",
    ), encoding="utf-8")
    result = cli("sync", "--workspace-root", str(root), "--adapter", "cargo",
                 "--dependency-category", "build-dependencies", "--write")
    assert result.returncode == 0, result.stdout + result.stderr
    assert index.get_package("cargo-app")["order"] == 0
    assert index.get_package("python-app")["order"] == 1


@pytest.mark.parametrize("drift", ["unassigned-addition", "possible-removal", "ambiguous-match"])
def test_sync_refuses_unresolved_changes(mixed_workspace, drift):
    root, index, cli = mixed_workspace
    if drift == "possible-removal":
        index.add_package("removed", layer="base", order=0, path="python/removed", ecosystem="pypi")
    else:
        extra = root / "python/extra"
        extra.mkdir()
        name = "index-toml-fixture-shared" if drift == "ambiguous-match" else "extra"
        (extra / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n', encoding="utf-8")
        if drift == "ambiguous-match":
            index.update_package("python-shared", path="python/old")
    original = index.path.read_bytes()
    result = cli("sync", "--workspace-root", str(root), "--adapter", "python", "--write")
    assert result.returncode == 1
    assert index.path.read_bytes() == original


def test_sync_recovers_from_failed_atomic_replace(mixed_workspace, monkeypatch, capsys):
    root, index, _ = mixed_workspace
    index.update_package("python-shared", path="python/old")
    original = index.path.read_bytes()
    args = ["--file", str(index.path), "sync", "--workspace-root", str(root), "--adapter", "python", "--write"]
    path_type = type(index.path)
    original_replace = path_type.replace

    def fail_index_replace(source, target):
        if target == index.path:
            raise PermissionError("simulated index replace failure")
        return original_replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(path_type, "replace", fail_index_replace)
        with pytest.raises(SystemExit) as error:
            main(args)
    assert error.value.code == 1
    assert "simulated index replace failure" in capsys.readouterr().err
    assert index.path.read_bytes() == original
    assert main(args) == 0
    assert index.get_package("python-shared")["path"] == "python/shared"


def test_sync_preserves_an_edit_made_during_workspace_discovery(mixed_workspace, monkeypatch):
    root, index, _ = mixed_workspace
    index.update_package("python-shared", path="python/old")
    manifest = root / "python/shared/pyproject.toml"
    concurrent_bytes = index.path.read_bytes() + b"\n# Concurrent edit\n"
    read_text = type(manifest).read_text
    read_bytes = type(manifest).read_bytes
    changed = False

    def edit_index_after_manifest_read(path):
        nonlocal changed
        if path == manifest and not changed:
            changed = True
            index.path.write_bytes(concurrent_bytes)

    def intercept(read):
        def read_and_edit(path, *args, **kwargs):
            content = read(path, *args, **kwargs)
            edit_index_after_manifest_read(path)
            return content

        return read_and_edit

    monkeypatch.setattr(type(manifest), "read_text", intercept(read_text))
    monkeypatch.setattr(type(manifest), "read_bytes", intercept(read_bytes))
    with pytest.raises(SystemExit) as error:
        main(["--file", str(index.path), "sync", "--workspace-root", str(root),
              "--adapter", "python", "--write"])
    assert error.value.code == 1
    assert changed, "The test must change the file during discovery"
    assert index.path.read_bytes() == concurrent_bytes
