from pathlib import Path

import pytest
from index_toml_core import IndexFile


def test_installed_core_uses_root_index_and_legacy_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    legacy = IndexFile()
    assert legacy.path == tmp_path / "pkgs/index.toml"
    legacy.initialize()
    root = IndexFile("index.toml")
    root.initialize()
    root.add_layer("core", order=10)

    assert IndexFile().list_layers() == [{"id": "core", "order": 10}]
    assert IndexFile("pkgs/index.toml").list_layers() == []
