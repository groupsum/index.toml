from index_toml_adapter_python import PythonWorkspaceAdapter

adapter = PythonWorkspaceAdapter()
assert adapter.normalize_name("example") == "example"
