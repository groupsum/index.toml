import json
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version as distribution_version
from pathlib import Path

import pytest
from index_toml import IndexFile, IndexValidationError
from index_toml.cli import main
from index_toml_cli import main as cli_main
from portalocker.exceptions import LockException


def test_quick_start_example_uses_repository_index() -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "examples/quick_start.py"],
        cwd=root,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "index.toml -> 070-facade (pkgs/070-facade)"


def test_file_crud_and_sorting(tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    with pytest.raises(FileExistsError):
        index.initialize()
    index.add_layer("app", order=10)
    index.add_layer("base", order=0, description="old")
    index.update_layer("base", description=None)
    index.add_package("web", layer="app", order=0, path="web", dependencies=[])
    index.add_package("zulu", layer="base", order=5, path="zulu")
    index.add_package("alpha", layer="base", order=5, path="alpha")
    index.update_package("web", order=10, dependencies=["alpha"])
    assert index.get_layer("base") == {"id": "base", "order": 0}
    assert index.get_package("web")["order"] == 10
    assert [item["id"] for item in index.list_layers()] == ["base", "app"]
    assert [item["id"] for item in index.list_packages()] == ["alpha", "zulu", "web"]
    assert [item["id"] for item in index.list_packages("app")] == ["web"]
    index.delete_package("web")
    index.delete_package("alpha")
    index.delete_package("zulu")
    index.delete_layer("app")
    index.delete_layer("base")
    assert index.read() == {"schema_version": "1.0.0", "layers": [], "packages": []}


def test_index_lock_blocks_a_second_writer_until_release(tmp_path):
    path = tmp_path / "nested" / "index.toml"
    index = IndexFile(path)
    index.initialize()
    competing_index = IndexFile(path)
    competing_index._lock.timeout = 0
    original = path.read_bytes()

    with index._lock:
        with pytest.raises(LockException):
            competing_index.add_layer("base", order=0)
        assert path.read_bytes() == original

    competing_index.add_layer("base", order=0)
    assert index.get_layer("base") == {"id": "base", "order": 0}


def test_invalid_mutations_leave_original_bytes(tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    index.add_layer("base", order=0)
    index.add_package("base", layer="base", order=0, path="base")
    index.add_package("app", layer="base", order=5, path="app", dependencies=["base"])
    original = index.path.read_bytes()
    for operation in (
        lambda: index.delete_layer("base"),
        lambda: index.delete_package("base"),
        lambda: index.add_layer("base", order=5),
        lambda: index.update_package("app", order=0),
        lambda: index.update_package("app", id="renamed"),
    ):
        with pytest.raises(IndexValidationError):
            operation()
        assert index.path.read_bytes() == original
    with pytest.raises(KeyError):
        index.get_package("missing")


@pytest.mark.parametrize("version", [
    "1.0.0", "1.1.0",
])
def test_array_of_tables_edits_preserve_unrelated_comments(tmp_path, version):
    index = IndexFile(tmp_path / "index.toml")
    index.path.write_text(
        f'# Index header\nschema_version = "{version}"\npackages = []\n\n'
        '[[layers]]\nid = "base" # Keep this\norder = 0\n',
        encoding="utf-8",
    )
    index.add_layer("app", order=10)
    index.update_layer("app", description="new")
    index.add_package("app", layer="app", order=0, path="pkgs/app", description="Keep")
    index.update_package("app", order=2)
    assert index.get_package("app")["description"] == "Keep"
    assert index.read()["schema_version"] == version
    text = index.path.read_text(encoding="utf-8")
    assert "# Index header" in text and '# Keep this' in text
    index.delete_package("app")
    index.delete_layer("app")
    index.delete_layer("base")
    assert index.list_layers() == []
    assert index.read()["schema_version"] == version


def test_cooperating_writers_preserve_records(tmp_path):
    path = tmp_path / "index.toml"
    IndexFile(path).initialize()

    def add(number):
        IndexFile(path).add_layer(f"layer-{number}", order=number)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(add, range(8)))
    assert len(IndexFile(path).list_layers()) == 8


def test_version_option_reports_each_entry_point_distribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    for command, prog, distribution in (
        (main, "index-toml", "index.toml"),
        (cli_main, "index-toml-cli", "index.toml-cli"),
    ):
        with pytest.raises(SystemExit) as exit_info:
            command(["--version"])
        assert exit_info.value.code == 0
        assert capsys.readouterr().out == f"{prog} {distribution_version(distribution)}\n"
    with pytest.raises(SystemExit) as exit_info:
        cli_main(["--help"])
    assert exit_info.value.code == 0
    assert "--version" in capsys.readouterr().out
    assert not (tmp_path / "index.toml").exists()


def test_cli(tmp_path, capsys):
    path = str(tmp_path / "index.toml")

    def cli(*args):
        return main(["--file", path, *args])

    assert cli("init") == 0
    assert cli("layer", "add", "base", '{"order": 0}') == 0
    assert cli("package", "add", "pkg", '{"layer":"base","order":0,"path":"pkg"}') == 0
    assert cli("package", "update", "pkg", '{"order":10}') == 0
    assert cli("package", "get", "pkg") == 0
    assert json.loads(capsys.readouterr().out)["order"] == 10
    assert cli("validate") == 0
    assert json.loads(capsys.readouterr().out) == {"valid": True}
    with pytest.raises(SystemExit, match="1"):
        cli("layer", "delete", "base")
    assert "unknown layer" in capsys.readouterr().err
    assert cli("package", "delete", "pkg") == 0
    assert cli("layer", "delete", "base") == 0


def test_facade_supports_legacy_cli(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def legacy_main(argv: list[str] | None = None) -> int:
        assert argv == ["validate"]
        return 7

    monkeypatch.setattr("index_toml.cli._main", legacy_main)
    assert main(["validate"]) == 7
    monkeypatch.setattr("sys.argv", ["index-toml", "--version"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"index-toml {distribution_version('index.toml')}\n"


@pytest.mark.parametrize(("command", "name"), [(main, "index-toml"), (cli_main, "index-toml-cli")])
def test_help_names_the_invoked_command(
    command: Callable[[list[str]], int], name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        command(["--help"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.startswith(f"usage: {name} ")


@pytest.mark.parametrize(
    ("args", "descriptions"),
    [
        ([], ("init create", "validate check", "show print", "layer manage", "package manage")),
        (["layer"], ("list show all layers", "get show", "add create", "update change", "delete remove")),
        (["package"], ("list show all packages", "get show", "add create", "update change", "delete remove")),
        (["package", "add"], ("package ID", "JSON object", "layer and path", "ecosystem")),
        (["package", "list"], ("filter by layer ID",)),
        (["layer", "add"], ("layer ID", "order for v1", "path for v2")),
        (["layer", "update"], ("JSON object", "null")),
        (["upgrade"], ("target schema version", "preview")),
        (["check"], ("workspace directory", "manifest format", "report format")),
        (["sync"], ("workspace directory", "dependency category", "Repeat", "all categories", "preview")),
    ],
)
def test_help_describes_commands_and_arguments(
    args: list[str], descriptions: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([*args, "--help"])
    assert exit_info.value.code == 0
    output = " ".join(capsys.readouterr().out.split())
    for description in descriptions:
        assert description in output
