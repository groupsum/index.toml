# index.toml

Use one lowercase `index.toml` to describe a repository's package layers, their dependency policy, and the packages assigned to them. This repository keeps its own index at [`index.toml`](../index.toml). All indexed paths are relative to the repository root, independent of the index file's location.

- [Layer 00 contracts](../pkgs/000-contracts/index.toml-contracts) ships the versioned schema and Python contract validator.
- [Layer 10 core](../pkgs/010-core/index.toml-core) implements file-backed reading and editing.
- [Layer 20 adapters](../pkgs/020-adapters) discovers Python/uv, Cargo, and pnpm workspaces through a shared protocol.
- [Layer 60 CLI](../pkgs/060-cli/index.toml-cli) implements the command-line interface and exposes the standalone `index-toml-cli` command.
- [Layer 70 facade](../pkgs/070-facade/index.toml) exports the public Python API and the `index-toml` command.

All seven distributions support CPython 3.10 through 3.15.

## Schema versions

An index is UTF-8 TOML with a SemVer `schema_version`, a `layers` array, and a `packages` array. The validator accepts `1.0.0` and `1.1.0`. The initializer writes `1.0.0`.

Schema 1.1.0 adds package groups, optional layer paths, and namespaced metadata on the document, layers, and packages. Layers can select a same-layer dependency policy and dependency-depth ordering. Upgrade previews the version change and preserves the existing index records and comments when applied.

```sh
uv run index-toml upgrade --to 1.1.0
uv run index-toml upgrade --to 1.1.0 --write
```

TOML arrays of tables and inline tables both represent records. Use `layers = []` or `packages = []` when empty. The [JSON Schema](../pkgs/000-contracts/index.toml-contracts/src/index_toml_contracts/index-v1.schema.json) defines record shape and accepted fields.

Each layer has a stable `id` and a unique nonnegative integer `order`. Each package has a repository-unique `id`, a layer ID, an explicit nonnegative integer `order` within that layer, and a repository-relative `path`. The path uses forward slashes and normalized segments. Use `.` for a package at the repository root. Validation checks path syntax without resolving filesystem contents. Independent packages may share an order or path. The CLI lists packages by layer order, package order, then package ID.

Optional `name` and `ecosystem` strings describe a package's external identity. Ecosystem labels are open-ended and never control validation. A single index can describe crates, scoped npm packages, PyPI distributions, and private packages together.

Optional `dependencies` names other package IDs in the same index. By default, a package can depend on an earlier layer or a lower package order in its own layer. A layer's `allowed_dependency_layers` can replace the default cross-layer rule. A package's `dependency_exceptions` can waive the ordering rule for individual declared dependencies. References must resolve and dependency cycles are invalid, including cycles involving exceptions.

## Python CLI

```sh
uv sync --locked
uv run index-toml validate
uv run index-toml check --workspace-root . --adapter python --format json
uv run index-toml layer list
uv run index-toml package get index.toml
uv run index-toml --file sandbox/index.toml init
```

To create a mixed index, create the parent directory first. The examples below use POSIX shell quoting.

```sh
uv run index-toml --file sandbox/index.toml layer add foundation '{"order":0}'
uv run index-toml --file sandbox/index.toml package add shared-rust '{"layer":"foundation","order":0,"path":"crates/shared","name":"shared","ecosystem":"cargo"}'
uv run index-toml --file sandbox/index.toml package add web-ui '{"layer":"foundation","order":10,"path":"apps/web","name":"@example/web","ecosystem":"npm","dependencies":["shared-rust"]}'
uv run index-toml --file sandbox/index.toml package update web-ui '{"order":20}'
uv run index-toml --file sandbox/index.toml package delete web-ui
uv run index-toml --file sandbox/index.toml package delete shared-rust
uv run index-toml --file sandbox/index.toml layer delete foundation
```

Use `update` to patch a record by ID. JSON `null` removes an optional field. IDs stay stable. Deletion fails while another record references the target. The editor preserves comments and formatting around edited records. Validation checks the declared architecture and requires no ecosystem tooling or package manifests.

## Development

```sh
uv sync --locked
uv run pytest
uv run index-toml validate
uv run --python 3.14 --group governance ssot validate .
uv run --python 3.14 --group governance ssot test run . --ids tst:package-index.contract tst:package-index.tooling
uv build --all-packages
```

The [SSOT registry](../.ssot/registry.json) links architecture decisions, specifications, features, and tests. The facade installs the CLI and core. The CLI installs the three built-in adapters. Core and the adapters share the contracts package.

Run `check` to compare the index with a workspace without editing files. The
selected workspace root is the base for repository-relative paths. Choose
`python`, `cargo`, or `pnpm` with `--adapter`. Use `--format json` for stable
diagnostic codes and expected and actual values. Exit status 1 indicates drift
or a discovery failure. Exit status 2 indicates invalid CLI usage.

Discovery reads workspace manifests and resolves declared local references.
Registry dependencies with no explicit local source are outside that graph.
The Python adapter indexes workspace packages and omits a uv workspace root
marked `package = false`.

Preview updates to matching packages with `index-toml sync --workspace-root . --adapter python`.
Add `--write` to apply the plan. Package additions, removals, and identity
changes require review. Use the repeatable `--dependency-category` flag to
select the dependency categories represented by the index. For a Cargo index
that tracks production edges, pass `--dependency-category dependencies
--dependency-category build-dependencies`. The default includes every category
reported by the selected adapter.

Run the workspace reconciliation tests with
`uv run --locked pytest --planned-index-features`. These tests exercise the
target behavior and fail until the corresponding feature is implemented.
For the release smoke test, build all seven wheels into one directory and run
`uv run --locked pytest --release-wheel-dir dist tests/test_release_wheels.py`.
The smoke test installs the candidate wheels in a fresh environment and exercises
both installed commands.

## Governance checks

Use Python 3.12 for the README, Ruff, ty, and SSOT checks. The workspace and installed-artifact suites cover CPython 3.10 through 3.15. The installed suite runs License Gate on Python 3.10–3.14, the range supported by the locked plugin release.

```sh
uv run --locked readme-standards check --root . --all
uv run --locked python tools/check_quality.py ruff
uv run --locked python tools/check_quality.py ty
uv run --locked ssot validate .
uv build --all-packages --no-sources --out-dir dist
uv run --locked pytest --release-wheel-dir dist tests/test_release_wheels.py
```

The quality gates track existing first-party diagnostics in the checked-in baseline. New diagnostics fail the gate. Remove the corresponding baseline entry when fixing an existing diagnostic.

The PyPI release workflow inventories members and dependencies from locked uv metadata. A release build verifies the candidate artifacts. Publish a normalized project name from that build after its local dependency artifacts are visible and hash-verified on PyPI.
