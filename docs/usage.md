# index.toml

Use one lowercase `index.toml` to describe a repository's package layers, their dependency policy, and the packages assigned to them. This repository keeps its own index at [`index.toml`](../index.toml). All indexed paths are relative to the repository root, independent of the index file's location.

- [Layer 00 contracts](../pkgs/000-contracts/index.toml-contracts) ships the versioned schema and Python contract validator.
- [Layer 10 core](../pkgs/010-core/index.toml-core) implements file-backed reading and editing.
- [Layer 20 adapters](../pkgs/020-adapters) discovers Python/uv, Cargo, and pnpm workspaces through a shared protocol.
- [Layer 60 CLI](../pkgs/060-cli/index.toml-cli) implements the command-line interface and exposes the standalone `index-toml-cli` command.
- [Layer 70 facade](../pkgs/070-facade/index.toml) exports the public Python API and the `index-toml` command.

All seven distributions support CPython 3.10 through 3.15.

## Schema compatibility and command support

Choose between the legacy mixed-ecosystem schemas (`1.0.0` and `1.1.0`) and the Python layout contract (`2.0.0`) using the tables below. For step-by-step v2 conversion instructions, see [Migrating a Python repository](#migrating-a-python-repository).

### Schema comparison

| Aspect | `1.0.0` (legacy) | `1.1.0` (legacy) | `2.0.0` (Python layout) |
| --- | --- | --- | --- |
| Ecosystem support | Any ecosystem (`ecosystem` optional; supports mixed PyPI, Cargo, pnpm, private) | Any ecosystem (`ecosystem` optional; supports mixed PyPI, Cargo, pnpm, private) | Python only (`ecosystem = "pypi"` required on every package, backed by `pyproject.toml`) |
| Layer ordering | Explicit unique nonnegative integer `order` per layer; optional `allowed_dependency_layers`; same-layer deps require lower `order` unless listed in `dependency_exceptions` | Explicit unique nonnegative integer `order` per layer; adds optional layer `path`, `same_layer_dependencies` (`ordered`, `allowed`, `forbidden`), `order_strategy` (`explicit`, `dependency_depth`), `groups`, and namespaced `metadata` | Derived from unique numeric prefix on layer `id` matching directory name under one shared parent (explicit layer `order` disallowed); strictly lower `(layer number, package order)` with no `allowed_dependency_layers` or `dependency_exceptions` |
| Source of dependency declarations | Declared in `index.toml` (`packages[].dependencies`, optional `dependency_exceptions`) | Declared in `index.toml` (`packages[].dependencies`, optional `dependency_exceptions`) | Read from static `project.dependencies` in each package's `pyproject.toml` (`packages[].dependencies` disallowed; dynamic, optional, and dev dependencies excluded) |
| Bundled JSON Schema | [`index-v1.schema.json`](../pkgs/000-contracts/index.toml-contracts/src/index_toml_contracts/index-v1.schema.json) | [`index-v1.1.schema.json`](../pkgs/000-contracts/index.toml-contracts/src/index_toml_contracts/index-v1.1.schema.json) | [`index-v2.schema.json`](../pkgs/000-contracts/index.toml-contracts/src/index_toml_contracts/index-v2.schema.json) |

### Command support

| Command | `1.0.0` | `1.1.0` | `2.0.0` |
| --- | --- | --- | --- |
| `discover` | Unsupported (requires `2.0.0`) | Unsupported (requires `2.0.0`) | Read-only; scans under the shared layer parent for `discovered`, `missing`, and `unregistered` `pyproject.toml` paths (skips caches, build dirs, symlinks, and workspace root) |
| `resolve` | Read-only; validates and returns the authored document unchanged | Read-only; validates and returns the authored document unchanged | Read-only; validates against `pyproject.toml` manifests and adds derived layer `order`, package `name`, and internal runtime `dependencies` (do not write back as `index.toml`) |
| `check` | Read-only; supports `--adapter python`, `cargo`, and `pnpm` | Read-only; supports `--adapter python`, `cargo`, and `pnpm` | Read-only; `--adapter python` only (`cargo` and `pnpm` rejected); compares resolved `runtime` edges and uv workspace membership |
| `sync` | Preview by default; `--write` updates `path` and `dependencies` only for `python`, `cargo`, or `pnpm` (additions, removals, and identity/ambiguity drift are blockers) | Preview by default; same adapter and write limits as `1.0.0`, plus recalculates `order` for layers using `order_strategy = "dependency_depth"` | Unsupported (disabled for both preview and `--write`; use `check` and edit `index.toml` explicitly) |

### Initialization, legacy retention, and upgrades

- **`init` writes `1.0.0`:** `index-toml init` creates an empty `1.0.0` index (`layers = []`, `packages = []`). For a new Python layout catalog, set `schema_version = "2.0.0"`, declare your numbered layers with `packages = []`, and run `index-toml discover` before registering packages.
- **When to keep a legacy index (`1.0.0` or `1.1.0`):** Keep v1 for mixed-ecosystem, Cargo, or pnpm workspaces; when you rely on `allowed_dependency_layers`, `dependency_exceptions`, non-`ordered` `same_layer_dependencies`, dynamic dependencies, or layers without matching numeric prefixes under a single root; or when you want `sync --write` to update `index.toml` from manifests.
- **Supported forward upgrades:** `index-toml upgrade --to <version>` previews changes by default and applies them atomically with `--write`. Supported forward paths are `1.0.0` -> `1.1.0`, `1.0.0` -> `2.0.0`, and `1.1.0` -> `2.0.0`. Repeating an upgrade to the current version is a no-op; downgrades are not supported. See [Migrating a Python repository](#migrating-a-python-repository) for the v2 migration checklist.

## Python layout contract 2.0.0

Place `index.toml` in the repository root. Declare each numbered layer directory and
the exact expected directory for each distribution. A package can be nested under
its layer. All layer paths share a parent. The numeric prefix on the layer ID
determines precedence and must match the directory. Each package requires `id`, `layer`, `order`, `path` and `ecosystem`.
Write zero explicitly for the first order within a layer. Gaps are valid.
The Python layout requires `ecosystem = "pypi"` and a matching `pyproject.toml`.
Read the distribution name and dependencies from that manifest.

```toml
schema_version = "2.0.0"

[[layers]]
id = "40-standards"
path = "pkgs/40-standards"

[[packages]]
id = "example-base"
layer = "40-standards"
order = 0
path = "pkgs/40-standards/example_base"
ecosystem = "pypi"

[[packages]]
id = "example-client"
layer = "40-standards"
order = 1
path = "pkgs/40-standards/example_client"
ecosystem = "pypi"
```

If `example-client` requires `example-base` in `project.dependencies`, this
passes. Changing the client order to zero fails. Any order in a lower-numbered
layer is allowed. Every edge strictly decreases the pair (layer number, order),
which also rules out cycles. The validator checks every static runtime requirement,
including requirements with markers and extras, without evaluating environment
markers. Optional dependency groups and development tools are outside this graph.
Dynamic runtime dependencies are rejected. Python distribution names are normalized
before matching. External requirements do not add internal edges.

`index-toml discover` lists discovered, missing and unregistered package paths.
Discovery looks beneath the common layer parent, ignores the workspace manifest
itself and skips caches, build output and symlinks. A moved package produces both
a missing and an unregistered path. Review these differences before editing.
`index-toml validate` checks the layout, identities and runtime edges.
`index-toml show` returns the authored document. `index-toml resolve` adds
derived layer numbers, distribution names and internal dependencies
for consumers. Never save that projection as the index. `check --workspace-root .
--adapter python` additionally checks uv workspace membership. The legacy `sync`
writer is disabled for v2 so a misplaced directory cannot rewrite the policy.

### Migrating a Python repository

1. Keep a version-controlled copy of the v1 index. With the new CLI installed, run
   `index-toml upgrade --to 2.0.0` at the repository root. This validates the
   candidate in memory. Migration preserves all package orders, including zero,
   and adds `ecosystem = "pypi"` to unlabeled Python packages. Existing declared dependencies must agree with manifests.
2. Review any conflict. Numbered layers need unique prefixes and matching paths.
   A missing layer path can only be inferred unambiguously from the old package
   declarations. Reconcile custom allowlists, dependency exceptions, aliases and
   conflicting orders deliberately. Depth-based orders become fixed declarations.
   Mixed ecosystems, Cargo and pnpm continue to use v1. Keep v1 when its policies
   cannot be represented. Update raw consumers to call `IndexFile(path).resolved()`.
3. Run `index-toml upgrade --to 2.0.0 --write`. The writer rechecks the index
   under lock and validates the candidate before atomic replacement. Review
   `git diff -- index.toml`, run `index-toml validate`, then run repository CI.
   Repeating the upgrade has no effect. Restore the reviewed v1 file to roll back.

For a new Python catalog, declare the layers and start with `packages = []`
at the top level. Run discovery, then register the expected package paths.
`index_toml_contracts.loads` and `validate` check document structure without
filesystem access. Use `load(path)` for full checkout validation.

## Legacy schema versions

An index is UTF-8 TOML with a SemVer `schema_version`, a `layers` array, and a `packages` array. The validator accepts 1.0.0, 1.1.0 and 2.0.0. The initializer writes `1.0.0`.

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
