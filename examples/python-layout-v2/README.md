# Python layout v2 example

This example uses schema 2.0.0 with two uv workspace members. The package
`demo-app` in `20-app` declares a runtime dependency on `demo-base` in
`10-base`. The workspace source entry points uv at the local package.

## Run the checks

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and make
Python 3.12 available to it. From the repository root, run:

```sh
cd examples/python-layout-v2
uv run --project ../.. --locked --python 3.12 index-toml validate
uv run --project ../.. --locked --python 3.12 index-toml discover
uv run --project ../.. --locked --python 3.12 index-toml resolve
uv run --project ../.. --locked --python 3.12 index-toml check --workspace-root . --adapter python
```

`--project ../..` uses the CLI from the repository's development environment.
The current directory stays here, so the commands read this example's index.
`discover` reports two package paths with no missing or unregistered entries.
`resolve` shows `demo-base` as a dependency of `demo-app`. `check` reports
`python: workspace matches the index`.

## Try an invalid dependency

In [the base manifest](pkgs/10-base/demo-base/pyproject.toml), change
`dependencies = []` to `dependencies = ["demo-app"]`, then rerun `validate`.
It exits with status 1 and reports:

```text
Expected a lower layer or strictly lower same-layer order:
pkgs/10-base/demo-base/pyproject.toml: demo-base (10-base, order 0) -> demo-app (20-app, order 0)
```

Restore `dependencies = []` and rerun `validate` to confirm the example passes
again.
