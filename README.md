# index.toml

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/groupsum/index.toml"><img src="https://raw.githubusercontent.com/groupsum/index.toml/master/docs/assets/index-toml.png" alt="index.toml logo showing a validated package index over stacked layers" width="300"></a></p>
<p align="center"><strong>index.toml</strong></p>
<p align="center">Development workspace for ecosystem-neutral package indexes</p>
<p align="center">
<a href="https://github.com/groupsum/index.toml/blob/master/pyproject.toml"><img alt="Workspace: uv" src="https://img.shields.io/static/v1?label=Workspace&amp;message=uv&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/pyproject.toml"><img alt="Workspace Python: &gt;=3.10,&lt;3.16" src="https://img.shields.io/static/v1?label=Workspace%20Python&amp;message=%3E%3D3.10%2C%3C3.16&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/NOTICE"><img alt="Notice: attribution" src="https://img.shields.io/static/v1?label=Notice&amp;message=attribution&amp;labelColor=292421&amp;color=994525"></a>
</p>
<p align="center">
<a href="https://github.com/groupsum/index.toml/actions/workflows/validate.yml"><img alt="CI: workflow status" src="https://github.com/groupsum/index.toml/actions/workflows/validate.yml/badge.svg?branch=master"></a>
<a href="https://github.com/groupsum/index.toml/actions/workflows/validate.yml"><img alt="README standards: CI gate" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=CI%20gate&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/.ssot/registry.json"><img alt="Governance: repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=repository%20policy&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/groupsum/index.toml/actions/workflows/validate.yml"><img alt="Evidence: validation results" src="https://img.shields.io/static/v1?label=Evidence&amp;message=validation%20results&amp;labelColor=292421&amp;color=67437E"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#packages">Packages</a> · <a href="#development-setup">Development Setup</a> · <a href="#validation">Validation</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license-and-attribution">License and Attribution</a></p>
<!-- readme-standards:end branding -->

---

## Overview

index.toml records package membership, layers, and allowed dependency edges across a monorepo. This uv workspace develops and verifies the seven Python distributions behind the toolkit. The facade exposes the public Python API and CLI. The core and contracts define catalog behavior, and the adapters reconcile Cargo, pnpm, and Python workspace membership.

See the [facade installation guide](pkgs/070-facade/index.toml/README.md#installation) to use index.toml in another project. The [usage guide](docs/usage.md) covers catalog validation, reconciliation, and schema migration.

---

## Packages

<!-- readme-standards:begin workspace.members -->
| Member | Purpose | README | Registry |
| --- | --- | --- | --- |
| index.toml-contracts | Schema and validation for ecosystem-neutral package indexes | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/000-contracts/index.toml-contracts/README.md) | [pypi](https://pypi.org/project/index.toml-contracts/) |
| index.toml-core | File-backed editor for ecosystem-neutral package indexes | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/010-core/index.toml-core/README.md) | [pypi](https://pypi.org/project/index.toml-core/) |
| index.toml-adapter-cargo | Workspace discovery adapter for Cargo | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/020-adapters/index.toml-adapter-cargo/README.md) | [pypi](https://pypi.org/project/index.toml-adapter-cargo/) |
| index.toml-adapter-pnpm | Workspace discovery adapter for Pnpm | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/020-adapters/index.toml-adapter-pnpm/README.md) | [pypi](https://pypi.org/project/index.toml-adapter-pnpm/) |
| index.toml-adapter-python | Workspace discovery adapter for Python | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/020-adapters/index.toml-adapter-python/README.md) | [pypi](https://pypi.org/project/index.toml-adapter-python/) |
| index.toml-cli | Command-line interface for ecosystem-neutral package indexes | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/060-cli/index.toml-cli/README.md) | [pypi](https://pypi.org/project/index.toml-cli/) |
| index.toml | Python API and CLI for ecosystem-neutral package indexes | [README](https://github.com/groupsum/index.toml/blob/master/pkgs/070-facade/index.toml/README.md) | [pypi](https://pypi.org/project/index.toml/) |
<!-- readme-standards:end workspace.members -->

---

## Development Setup

From the repository root, install the locked development environment with uv and Python 3.12:

```bash
uv sync --locked --all-packages --python 3.12
```

The workspace declares Python 3.10 through 3.15. Use Python 3.12 for the governance commands below.

---

## Validation

```bash
uv run --locked --all-packages pytest -q
uv run --locked --python 3.12 index-toml check --workspace-root . --adapter python
uv run --locked --python 3.12 readme-standards check --root . --all
```

The [validation workflow](https://github.com/groupsum/index.toml/actions/workflows/validate.yml) also checks package inventory, Ruff, ty, SSOT-linked tests, and installed distributions. See [the linked test source](tests/test_contract.py) for catalog contract coverage.

---

## Contributing

Open a focused pull request with regression coverage for the behavior being changed. Update the owning member guide when its public interface changes, and run workspace reconciliation when changing package membership or local dependency edges. Review reconciliation previews before writing catalog changes.

---

## Governance

The repository maintainers review package policy and release scope. The [root catalog](index.toml) records package membership and layer policy, and the [SSOT registry](.ssot/registry.json) records decisions, claims, and linked tests. Release verification checks artifact hashes and clean registry installs.

---

## License and Attribution

### License

<!-- readme-standards:begin license -->
Licensed under `Apache-2.0`. See [LICENSE](https://github.com/groupsum/index.toml/blob/master/LICENSE).
<!-- readme-standards:end license -->

### Notices

<!-- readme-standards:begin notices -->
See [NOTICE](https://github.com/groupsum/index.toml/blob/master/NOTICE) for attribution.
<!-- readme-standards:end notices -->
