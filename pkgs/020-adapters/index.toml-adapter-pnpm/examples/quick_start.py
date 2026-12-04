from index_toml_adapter_pnpm import PnpmWorkspaceAdapter

adapter = PnpmWorkspaceAdapter()
assert adapter.normalize_name("example") == "example"
