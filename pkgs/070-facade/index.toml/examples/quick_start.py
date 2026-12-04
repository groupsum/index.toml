from index_toml import loads

index = loads('schema_version = "1.0.0"\nlayers = []\npackages = []\n')
assert index["packages"] == []
