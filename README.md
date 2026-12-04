# index.toml-workspace

<!-- readme-standards:begin branding -->
<p align="center"><a href="https://github.com/groupsum/index.toml"><img src="https://raw.githubusercontent.com/groupsum/index.toml/master/docs/assets/index-toml.png" alt="index.toml logo showing a validated package index over stacked layers" width="300"></a></p>
<p align="center"><strong>index.toml-workspace</strong></p>
<p align="center">Development workspace for ecosystem-neutral package indexes</p>
<p align="center">
<a href="https://pypi.org/project/index.toml-workspace/"><img alt="pypi: index.toml-workspace unpublished" src="https://img.shields.io/static/v1?label=pypi&amp;message=index.toml-workspace%20unpublished&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/pyproject.toml"><img alt="Source version: 0.3.4" src="https://img.shields.io/static/v1?label=Source%20version&amp;message=0.3.4&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/pyproject.toml"><img alt="Python: &gt;=3.10,&lt;3.16" src="https://img.shields.io/static/v1?label=Python&amp;message=%3E%3D3.10%2C%3C3.16&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/pyproject.toml"><img alt="Layer: workspace" src="https://img.shields.io/static/v1?label=Layer&amp;message=workspace&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/README.md#lifecycle-and-migration"><img alt="Lifecycle: experimental" src="https://img.shields.io/static/v1?label=Lifecycle&amp;message=experimental&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/static/v1?label=License&amp;message=Apache-2.0&amp;labelColor=292421&amp;color=994525"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/NOTICE"><img alt="Notice: attribution" src="https://img.shields.io/static/v1?label=Notice&amp;message=attribution&amp;labelColor=292421&amp;color=994525"></a>
</p>
<p align="center">
<a href="https://pypi.org/project/index.toml-workspace/"><img alt="pypi downloads: index.toml-workspace: unpublished" src="https://img.shields.io/static/v1?label=pypi%20downloads&amp;message=index.toml-workspace%3A%20unpublished&amp;labelColor=292421&amp;color=805500"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/README.md"><img alt="README hits: index.toml-workspace" src="https://hits.sh/github.com/groupsum/index.toml/README.md.svg?label=README%20hits&amp;labelColor=292421&amp;color=08704E"></a>
</p>
<p align="center">
<a href="https://github.com/groupsum/index.toml/actions/workflows/validate.yml"><img alt="README standards: CI gate" src="https://img.shields.io/static/v1?label=README%20standards&amp;message=CI%20gate&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/groupsum/index.toml/actions/workflows/validate.yml"><img alt="Tests: repository CI" src="https://img.shields.io/static/v1?label=Tests&amp;message=repository%20CI&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/.ssot/registry.json"><img alt="Certification: not applicable" src="https://img.shields.io/static/v1?label=Certification&amp;message=not%20applicable&amp;labelColor=292421&amp;color=5F584F"></a>
<a href="https://github.com/groupsum/index.toml/blob/master/.ssot/registry.json"><img alt="Governance: repository policy" src="https://img.shields.io/static/v1?label=Governance&amp;message=repository%20policy&amp;labelColor=292421&amp;color=67437E"></a>
<a href="https://github.com/groupsum/index.toml/actions/workflows/validate.yml"><img alt="Evidence: validation results" src="https://img.shields.io/static/v1?label=Evidence&amp;message=validation%20results&amp;labelColor=292421&amp;color=67437E"></a>
</p>
<p align="center"><a href="#overview">Overview</a> · <a href="#installation">Installation</a> · <a href="#quick-start">Quick Start</a> · <a href="#usage">Usage</a> · <a href="#public-api-and-import-surfaces">API</a> · <a href="#contributing">Contributing</a> · <a href="#governance">Governance</a> · <a href="#license">License</a></p>
<!-- readme-standards:end branding -->

---

## Overview

### Summary

Develop and verify the seven Python distributions behind index.toml. The root index records packages, layers, and allowed dependency edges.

### Why This Package

The package index records package ownership and dependency directions across ecosystems.

### When to Use

Use this workspace when changing or qualifying the seven distributions.

### Features

Inventory, dependency-direction checks, installed-distribution verification, and SSOT-linked evidence.

### Non-Goals

The tooling analyzes manifests and inventories. Package managers resolve and install dependencies.

---

## Getting Started

### Prerequisites

Use uv and Python 3.12 for workspace governance.

### Installation

#### Install with uv

<!-- readme-standards:begin installation.uv -->
This is a source-only workspace or test harness, not an installable distribution. From its checkout, synchronize the declared environment:

```bash
uv sync
```
<!-- readme-standards:end installation.uv -->

#### Install with pip

<!-- readme-standards:begin installation.pip -->
This is a source-only workspace or test harness, not an installable distribution. Use the uv checkout workflow above; this installer does not install the harness itself.
<!-- readme-standards:end installation.pip -->

#### Install with Poetry

<!-- readme-standards:begin installation.poetry -->
This is a source-only workspace or test harness, not an installable distribution. Use the uv checkout workflow above; this installer does not install the harness itself.
<!-- readme-standards:end installation.poetry -->

### Quick Start

#### Example

<!-- readme-standards:begin example.quick-start -->
Source: [examples/quick_start.py](https://github.com/groupsum/index.toml/blob/master/examples/quick_start.py).

```python
from index_toml import load

index = load("index.toml")
assert index["schema_version"] == "1.1.0"
```
<!-- readme-standards:end example.quick-start -->

#### Expected Result

The command or assertion in the quick-start example completes successfully.

---

## Usage

### Common Workflows

<!-- readme-standards:begin example.usage -->
Source: [examples/usage.py](https://github.com/groupsum/index.toml/blob/master/examples/usage.py).

```python
from pathlib import Path

from index_toml import IndexFile, check_workspace
from index_toml_adapter_python import PythonWorkspaceAdapter

root = Path.cwd()
assert check_workspace(IndexFile(root / "index.toml"), root, PythonWorkspaceAdapter()).ok
```
<!-- readme-standards:end example.usage -->

### Configuration

Use the schema version declared by your index. Resolve package paths from the workspace root.

### Error Handling

Check validation exceptions or CLI exit codes before committing an index change.

### Best Practices

Use a read-only reconciliation check in CI and review sync previews before writing.

---

## Package Boundary

### What It Owns

The owning repository layer is workspace. The root inventory identifies the package and its allowed dependencies.

### Public API and Import Surfaces

Install `index.toml` for the public Python API and CLI. The virtual workspace groups tooling and tests.

### Entry Points

<!-- readme-standards:begin entry-points -->
This package declares no command-line, GUI, or plugin entry points in its manifest.
<!-- readme-standards:end entry-points -->

### Injected Dependencies

Use explicit paths when tooling runs outside the workspace root.

### Protocol Consumers

The reconciliation engine consumes the shared workspace adapter protocol.

### Extensions

A new ecosystem adapter implements normalized names, member discovery, and dependency edge reporting.

---

## Operations and Readiness

### Operational Requirements

Use a readable local checkout. Index mutation also requires write access to the index directory.

### Health and Observability

Inspect validation diagnostics and reconciliation differences to locate manifest drift.

### Security and Resource Limits

Use workspace paths you trust and review proposed writes before applying them.

### Compatibility

The Python distributions support CPython 3.10–3.15. The index reader accepts schema 1.0.0 and 1.1.0.

---

## Verification

### Tests

See the [linked test source](tests/test_contract.py) and run the workspace suite with uv.

### Certification Status

Read the [SSOT release records](https://github.com/groupsum/index.toml/blob/master/.ssot/registry.json) for the assurance scope of each released version.

### Evidence

The [validation workflow](https://github.com/groupsum/index.toml/actions/workflows/validate.yml) records workspace, installed-artifact, and SSOT-linked results.

---

## FAQ

### Why

A package inventory gives CI a common view of package membership and declared relationships.

### How

Use the adapter that matches your native manifests and compare its discovery output with the inventory.

### When

Reconcile the inventory whenever package membership or local dependency edges change.

---

## Documentation and Related Packages

### More Documentation

[Schema and command guide](docs/usage.md) · [Package inventory](index.toml) · [SSOT registry](.ssot/registry.json).

### Related Packages

The facade installs the CLI and core. The CLI installs the built-in adapters. The contracts package defines their shared types.

### Project Links

<!-- readme-standards:begin project-links -->
- [Documentation](https://github.com/groupsum/index.toml/blob/master/docs/usage.md)
- [Issues](https://github.com/groupsum/index.toml/issues)
- [Repository](https://github.com/groupsum/index.toml)
- [pypi: index.toml-workspace](https://pypi.org/project/index.toml-workspace/)
<!-- readme-standards:end project-links -->

---

## Contributing

### How to Contribute

Open a focused pull request with regression coverage for the behavior being changed.

### Development Setup

Install the locked uv workspace and run pytest from the repository root.

### Notes for Maintainers

Verify the hashes and clean registry installs of the artifacts selected for publication.

---

## Governance

### Ownership and Decision Making

The repository maintainers own package policy and review release scope.

### Standards and Policies

The root index owns package membership and layer policy. The SSOT registry owns decisions, claims, and test links.

### Lifecycle and Migration

Preview schema upgrades first. The tool still reads both supported schema versions.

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
