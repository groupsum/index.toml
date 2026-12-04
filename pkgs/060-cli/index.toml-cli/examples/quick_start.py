from index_toml_cli import main

try:
    main(["--help"])
except SystemExit as result:
    assert result.code == 0
