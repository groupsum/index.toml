from pathlib import Path

import pytest
from index_toml_cli import main


def test_installed_cli_validates_default_root_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["--file", "index.toml", "init"]) == 0
    assert main(["validate"]) == 0
    with pytest.raises(SystemExit) as error:
        main(["--file", "missing.toml", "validate"])
    assert error.value.code == 1
