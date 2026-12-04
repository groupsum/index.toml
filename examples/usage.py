from pathlib import Path

from index_toml import IndexFile, check_workspace
from index_toml_adapter_python import PythonWorkspaceAdapter

root = Path.cwd()
assert check_workspace(IndexFile(root / "index.toml"), root, PythonWorkspaceAdapter()).ok
