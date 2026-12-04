from index_toml_adapter_cargo import CargoWorkspaceAdapter

adapter = CargoWorkspaceAdapter()
assert adapter.normalize_name("example") == "example"
