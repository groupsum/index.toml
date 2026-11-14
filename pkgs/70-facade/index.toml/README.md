# index.toml

Use `index-toml validate` to validate `pkgs/index.toml` from the repository root. The global `--file` option selects another path. Run `index-toml --help` for the available commands.

The `index-toml` entry point forwards to the CLI implementation in `index.toml-cli`.

`from index_toml import IndexFile` provides file-backed validation and CRUD for layers and packages. Call `initialize()` to create an empty index. Add operations take an ID and explicit order. Package creation also takes a layer and path. Updates patch fields and use `None` to remove optional fields. Read operations return decoded dictionaries.

Each edit locks the index for cooperating writers, validates the whole candidate document, and replaces the file atomically. To delete a referenced record, update the records that refer to it first.
