# Contributing to index.toml

Include a minimal workspace that shows the issue. Name the adapter (Cargo,
pnpm or Python), the package membership or dependency edge you expected,
and the result you saw. Use synthetic manifests for private workspaces.

## Set up and test

Run these commands from the repository root with uv and Python 3.12.

```sh
uv sync --locked --all-packages --python 3.12
uv run --locked --all-packages pytest -q
uv run --locked --python 3.12 index-toml check --workspace-root . --adapter python
uv run --locked --python 3.12 readme-standards check --root . --all
```

For a cross-ecosystem example, start with [the mixed workspace](tests/fixtures/mixed-workspace).
Add regression coverage for the behavior you change. Update the owning
package guide when its public interface changes.

If package membership or local dependency edges change, run workspace
reconciliation and review the preview before writing catalog changes.
Summarize any changed edges in the pull request.

## Shared contribution workflow

See the [Groupsum contribution guide](https://github.com/groupsum/.github/blob/master/CONTRIBUTING.md)
for finding a task and opening a pull request. Follow the local instructions
above for this repository. The discovery question is optional.
