# Package Index

Use one lowercase `index.toml` to describe a repository's package layers, their dependency policy, and the packages assigned to them. This repository keeps its own index at [`pkgs/index.toml`](pkgs/index.toml). All indexed paths are relative to the repository root, independent of the index file's location.

- [Layer 00 contracts](pkgs/00-contracts/groupsum-package-index-contracts) ships the versioned schema and Python contract validator.
- [Layer 10 tooling](pkgs/10-tooling/groupsum-package-index) ships the Python API and CLI.

Both distributions support CPython 3.10 through 3.15.

## Version 1 contract

An index is UTF-8 TOML with integer `schema_version = 1`, a `layers` array, and a `packages` array. TOML arrays of tables and inline tables both represent records. Use `layers = []` or `packages = []` when empty. The [JSON Schema](pkgs/00-contracts/groupsum-package-index-contracts/src/groupsum_package_index_contracts/index-v1.schema.json) defines record shape and accepted fields.

Each layer has a stable `id` and a unique nonnegative integer `order`. Each package has a repository-unique `id`, a layer ID, an explicit nonnegative integer `order` within that layer, and a repository-relative `path`. The path uses forward slashes and normalized segments. Use `.` for a package at the repository root. Validation checks path syntax without resolving filesystem contents. Independent packages may share an order or path. The CLI lists packages by layer order, package order, then package ID.

Optional `name` and `ecosystem` strings describe a package's external identity. Ecosystem labels are open-ended and never control validation. A single index can describe crates, scoped npm packages, PyPI distributions, and private packages together.

Optional `dependencies` names other package IDs in the same index. By default, a package can depend on an earlier layer or a lower package order in its own layer. A layer's `allowed_dependency_layers` can replace the default cross-layer rule. A package's `dependency_exceptions` can waive the ordering rule for individual declared dependencies. References must resolve and dependency cycles are invalid, including cycles involving exceptions.

## Python CLI

```sh
uv sync --locked
uv run package-index validate
uv run package-index layer list
uv run package-index package get groupsum-package-index
uv run package-index --file sandbox/index.toml init
```

To create a mixed index, create the parent directory first. The examples below use POSIX shell quoting.

```sh
uv run package-index --file sandbox/index.toml layer add foundation '{"order":0}'
uv run package-index --file sandbox/index.toml package add shared-rust '{"layer":"foundation","order":0,"path":"crates/shared","name":"shared","ecosystem":"cargo"}'
uv run package-index --file sandbox/index.toml package add web-ui '{"layer":"foundation","order":10,"path":"apps/web","name":"@example/web","ecosystem":"npm","dependencies":["shared-rust"]}'
uv run package-index --file sandbox/index.toml package update web-ui '{"order":20}'
uv run package-index --file sandbox/index.toml package delete web-ui
uv run package-index --file sandbox/index.toml package delete shared-rust
uv run package-index --file sandbox/index.toml layer delete foundation
```

Use `update` to patch a record by ID. JSON `null` removes an optional field. IDs stay stable. Deletion fails while another record references the target. The editor preserves comments and formatting around edited records. Validation checks the declared architecture and requires no ecosystem tooling or package manifests.

## Development

```sh
uv sync --locked
uv run pytest
uv run package-index validate
uv run --python 3.14 --group governance ssot validate .
uv run --python 3.14 --group governance ssot test run . --ids tst:package-index.contract tst:package-index.tooling
uv build --all-packages
```

The [SSOT registry](.ssot/registry.json) links architecture decisions, specifications, features, and tests. The distributions can be built from this workspace and installed separately. The tooling distribution depends on the contracts distribution.
