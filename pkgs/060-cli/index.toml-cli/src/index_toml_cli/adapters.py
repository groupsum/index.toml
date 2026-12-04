"""Built-in workspace adapter selection shared by both CLI entry points."""

from index_toml_adapter_cargo import CargoWorkspaceAdapter
from index_toml_adapter_pnpm import PnpmWorkspaceAdapter
from index_toml_adapter_python import PythonWorkspaceAdapter

ADAPTERS = {
    adapter.name: adapter
    for adapter in (PythonWorkspaceAdapter, CargoWorkspaceAdapter, PnpmWorkspaceAdapter)
}
