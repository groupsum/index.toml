from pathlib import Path

from index_toml import IndexFile, load


def test_installed_facade_can_edit_and_load_an_index(tmp_path: Path) -> None:
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    index.add_layer("core", order=10)
    index.add_package("demo", layer="core", order=0, path="packages/demo")
    assert load(index.path)["packages"][0]["id"] == "demo"
