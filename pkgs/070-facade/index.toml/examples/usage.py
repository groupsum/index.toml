from pathlib import Path
from tempfile import TemporaryDirectory

from index_toml import IndexFile

with TemporaryDirectory() as directory:
    index = IndexFile(Path(directory) / "index.toml")
    index.initialize()
    index.add_layer("core", order=10)
    index.add_package("demo", layer="core", order=0, path="packages/demo")
    assert index.get_package("demo")["path"] == "packages/demo"
