from index_toml import load

index = load("index.toml")
assert index["schema_version"] == "1.1.0"
