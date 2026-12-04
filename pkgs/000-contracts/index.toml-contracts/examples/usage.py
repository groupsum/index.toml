from index_toml_contracts import loads

document = loads('schema_version = "1.1.0"\nlayers = []\npackages = []\n')
assert document["packages"] == []
