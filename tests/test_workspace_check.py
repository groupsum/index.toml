import json

def test_check_reports_drift_deterministically(mixed_workspace):
    root, index, cli = mixed_workspace
    index.update_package("python-shared", path="python/old")
    index.update_package("python-app", name="outdated", dependencies=[])
    index.add_package(
        "python-removed", layer="base", order=0, path="python/removed",
        ecosystem="pypi", name="removed",
    )
    (root / "python/extra").mkdir()
    (root / "python/extra/pyproject.toml").write_text('[project]\nname = "extra"\n', encoding="utf-8")
    original = index.path.read_bytes()
    args = ("check", "--workspace-root", str(root), "--adapter", "python")
    result = cli(*args, "--format", "json")
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["adapter"] == "python"
    assert not report["ok"]
    assert {row["code"] for row in report["differences"]} == {
        "dependency_mismatch", "identity_mismatch", "missing_index_record",
        "missing_workspace_member", "path_mismatch",
    }
    assert report == json.loads(cli(*args, "--format", "json").stdout)
    for identifier in ("python-app", "python-shared", "python-removed", "extra"):
        assert identifier in result.stdout
    assert "pyproject.toml" in result.stdout
    text = cli(*args, "--format", "text")
    assert text.returncode == 1
    assert "python-app" in text.stdout
    assert index.path.read_bytes() == original


def test_check_reports_ambiguous_identity(mixed_workspace):
    root, index, cli = mixed_workspace
    duplicate = root / "python/duplicate"
    duplicate.mkdir()
    (duplicate / "pyproject.toml").write_text('[project]\nname = "index-toml-fixture-shared"\n', encoding="utf-8")
    index.update_package("python-shared", path="python/old")
    result = cli("check", "--workspace-root", str(root), "--adapter", "python", "--format", "json")
    assert result.returncode == 1
    assert "ambiguous" in result.stdout.lower()
    assert "index-toml-fixture-shared" in result.stdout


def test_check_rejects_invalid_usage(mixed_workspace):
    root, _, cli = mixed_workspace
    assert cli("check", "--workspace-root", str(root), "--adapter", "unknown").returncode == 2
