from index_toml_contracts import loads


def test_installed_contract_reads_both_bundled_schemas() -> None:
    for version in ("1.0.0", "1.1.0"):
        document = loads(f'schema_version = "{version}"\nlayers = []\npackages = []\n')
        assert document["schema_version"] == version
