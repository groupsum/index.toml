from pathlib import Path
from tempfile import TemporaryDirectory

from index_toml_core import IndexFile

with TemporaryDirectory() as directory:
    index = IndexFile(Path(directory) / "index.toml")
    index.initialize()
    index.add_layer("core", order=10)
    assert index.get_layer("core")["order"] == 10
