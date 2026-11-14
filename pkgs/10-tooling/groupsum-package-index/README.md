# Groupsum Package Index

Use `package-index validate` to validate `pkgs/index.toml` from the repository root. The global `--file` option selects another path. Run `package-index --help` for the available commands.

`from groupsum_package_index import IndexFile` provides file-backed validation and CRUD for layers and packages. Call `initialize()` to create an empty index. Add operations take an ID and explicit order. Package creation also takes a layer and path. Updates patch fields and use `None` to remove optional fields. Read operations return decoded dictionaries.

Each edit locks the index for cooperating writers, validates the whole candidate document, and replaces the file atomically. To delete a referenced record, update the records that refer to it first.
