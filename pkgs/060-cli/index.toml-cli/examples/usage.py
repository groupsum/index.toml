from pathlib import Path
from tempfile import TemporaryDirectory

from index_toml_cli import main

with TemporaryDirectory() as directory:
    index = str(Path(directory) / "index.toml")
    assert main(["--file", index, "init"]) == 0
    assert main(["--file", index, "validate"]) == 0
