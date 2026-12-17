"""Compare adapter snapshots with declared package identities and edges."""

from collections import defaultdict
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import tomlkit
from index_toml_contracts import LAYOUT_VERSION, IndexValidationError, loads
from index_toml_contracts.workspace import (
    WorkspaceAdapter, WorkspaceDependency, WorkspaceDiagnostic, WorkspaceMember, WorkspaceSnapshot,
)

from . import IndexFile


@dataclass(frozen=True)
class WorkspaceDifference:
    code: str
    package_id: str | None = None
    identity: str | None = None
    manifest: str | None = None
    expected: str | int | tuple[str, ...] | None = None
    actual: str | int | tuple[str, ...] | None = None


@dataclass(frozen=True)
class WorkspaceCheck:
    adapter: str
    ecosystem: str
    matches: tuple[tuple[str, WorkspaceMember], ...]
    differences: tuple[WorkspaceDifference, ...]
    diagnostics: tuple[WorkspaceDiagnostic, ...]
    dependencies: tuple[WorkspaceDependency, ...] = ()

    @property
    def ok(self) -> bool:
        return not (self.differences or self.diagnostics)


def check_workspace(index: IndexFile, root: Path, adapter: WorkspaceAdapter) -> WorkspaceCheck:
    """Read the index and compare it with the selected workspace without writing."""
    document = index.resolved()
    if document["schema_version"] == LAYOUT_VERSION and adapter.name != "python":
        raise IndexValidationError("Layout v2 requires the Python adapter")
    return _compare(document, adapter, adapter.discover(root.resolve()))


def _compare(document: dict, adapter: WorkspaceAdapter, snapshot: WorkspaceSnapshot) -> WorkspaceCheck:
    if snapshot.diagnostics:
        diagnostics = sorted(snapshot.diagnostics, key=lambda item: (item.manifest, item.code, item.message))
        return WorkspaceCheck(adapter.name, adapter.ecosystem, (), (), tuple(diagnostics))

    packages = sorted(
        (package for package in document["packages"] if package.get("ecosystem") == adapter.ecosystem),
        key=lambda package: package["id"],
    )
    by_path = defaultdict(list)
    by_name = defaultdict(list)
    for member in sorted(snapshot.members, key=lambda member: (member.path, member.identity)):
        by_path[member.path].append(member)
        by_name[member.identity].append(member)

    candidates = defaultdict(list)
    differences = []
    claimed = set()
    for package in packages:
        identifier = package["id"]
        identity = adapter.normalize_name(package.get("name", identifier))
        paths = by_path[package["path"]]
        names = by_name[identity]
        exact = [member for member in paths if member in names]
        options = exact or list(dict.fromkeys([*paths, *names]))
        if len(options) > 1:
            claimed.update(member.path for member in options)
            differences.append(WorkspaceDifference(
                "ambiguous_match", identifier, identity, actual=tuple(member.manifest for member in options),
            ))
        elif options:
            member = options[0]
            claimed.add(member.path)
            candidates[member.path].append((package, identity, member))
        else:
            differences.append(WorkspaceDifference("missing_workspace_member", identifier, identity, expected=package["path"]))

    matches = {}
    for path, options in sorted(candidates.items()):
        if len(options) > 1:
            differences.extend(
                WorkspaceDifference("ambiguous_match", package["id"], identity, member.manifest, actual=path)
                for package, identity, member in options
            )
            continue
        package, identity, member = options[0]
        matches[package["id"]] = member
        if path != package["path"]:
            differences.append(WorkspaceDifference(
                "path_mismatch", package["id"], identity, member.manifest, package["path"], path,
            ))
        if identity != member.identity:
            differences.append(WorkspaceDifference(
                "identity_mismatch", package["id"], identity, member.manifest,
                package.get("name", package["id"]), member.name,
            ))

    for member in sorted(snapshot.members, key=lambda member: (member.path, member.identity)):
        if member.path not in claimed:
            differences.append(WorkspaceDifference(
                "missing_index_record", identity=member.identity, manifest=member.manifest, actual=member.path,
            ))

    ids = {member.path: identifier for identifier, member in matches.items()}
    actual_edges = defaultdict(set)
    for edge in snapshot.dependencies:
        if document["schema_version"] == LAYOUT_VERSION and edge.category != "runtime":
            continue
        if edge.source in ids and edge.target in ids:
            actual_edges[ids[edge.source]].add(ids[edge.target])
    selected_ids = {package["id"] for package in packages}
    for package in packages:
        identifier = package["id"]
        if identifier not in matches:
            continue
        expected = set(package.get("dependencies", [])) & selected_ids
        actual = actual_edges[identifier]
        if expected != actual:
            member = matches[identifier]
            differences.append(WorkspaceDifference(
                "dependency_mismatch", identifier, member.identity, member.manifest,
                tuple(sorted(expected)), tuple(sorted(actual)),
            ))

    differences.sort(key=lambda item: (item.code, item.package_id or "", item.identity or "", item.manifest or ""))
    dependencies = tuple(sorted(snapshot.dependencies, key=lambda edge: (
        edge.source, edge.target, edge.category, edge.manifest, edge.declaration, edge.condition or "",
    )))
    return WorkspaceCheck(
        adapter.name, adapter.ecosystem, tuple(sorted(matches.items())), tuple(differences), (), dependencies,
    )


@dataclass(frozen=True)
class WorkspaceSync:
    changes: tuple[WorkspaceDifference, ...]
    blockers: tuple[WorkspaceDifference, ...]
    diagnostics: tuple[WorkspaceDiagnostic, ...]
    written: bool = False

    @property
    def ok(self) -> bool:
        return not (self.blockers or self.diagnostics)


def sync_workspace(
    index: IndexFile, root: Path, adapter: WorkspaceAdapter, *,
    write: bool = False, dependency_categories: frozenset[str] | None = None,
) -> WorkspaceSync:
    """Reconcile existing records against one adapter's dependency projection."""
    original = index.path.read_bytes()
    source = original.decode("utf-8")
    document = loads(source)
    if document["schema_version"] == LAYOUT_VERSION:
        raise IndexValidationError("Layout v2 is authoritative. Use check and reconcile paths explicitly.")
    root = root.resolve()
    _validate_dependency_categories(adapter.name, dependency_categories)

    def discover():
        snapshot = adapter.discover(root)
        if dependency_categories is None:
            return snapshot
        return WorkspaceSnapshot(
            snapshot.members,
            tuple(edge for edge in snapshot.dependencies if edge.category in dependency_categories),
            snapshot.diagnostics,
        )

    snapshot = discover()
    comparison = _compare(document, adapter, snapshot)
    editable = {"path_mismatch": "path", "dependency_mismatch": "dependencies"}
    blockers = tuple(item for item in comparison.differences if item.code not in editable)
    changes = tuple(item for item in comparison.differences if item.code in editable)
    if blockers or comparison.diagnostics:
        return WorkspaceSync(changes, blockers, comparison.diagnostics)

    edited = tomlkit.parse(source)
    packages = {record["id"]: record for record in edited["packages"]}
    for change in changes:
        package = packages[change.package_id]
        field = editable[change.code]
        if field == "dependencies":
            old_edges = list(package.get(field, []))
            retained = [target for target in old_edges if target not in change.expected or target in change.actual]
            package[field] = retained + [target for target in change.actual if target not in retained]
        else:
            package[field] = change.actual
    try:
        if changes:
            changes += _update_dependency_depths(edited, adapter.ecosystem)
        candidate = edited.as_string() if changes else source
        loads(candidate)
    except IndexValidationError as error:
        diagnostic = WorkspaceDiagnostic("invalid_sync_candidate", index.path.name, str(error))
        return WorkspaceSync(changes, (), (diagnostic,))
    if write:
        if discover() != snapshot:
            raise IndexValidationError("Workspace changed while planning the sync")
        index._apply_if_current(original, candidate)
    return WorkspaceSync(changes, (), (), written=write and bool(changes))


def _update_dependency_depths(document, ecosystem: str) -> tuple[WorkspaceDifference, ...]:
    derived = {layer["id"] for layer in document["layers"] if layer.get("order_strategy") == "dependency_depth"}
    packages = {record["id"]: record for record in document["packages"]}
    graph = {
        identifier: sorted(target for target in record.get("dependencies", [])
                           if packages[target]["layer"] == record["layer"])
        for identifier, record in packages.items() if record["layer"] in derived
    }
    changes = []
    try:
        for identifier in TopologicalSorter(graph).static_order():
            record = packages[identifier]
            if record.get("ecosystem") != ecosystem:
                continue
            order = max((packages[parent]["order"] for parent in graph[identifier]), default=-1) + 1
            if order != record["order"]:
                changes.append(WorkspaceDifference(
                    "derived_order_mismatch", package_id=identifier,
                    expected=int(record["order"]), actual=int(order),
                ))
                record["order"] = order
    except CycleError as error:
        raise IndexValidationError("Sync would introduce a same-layer dependency cycle") from error
    return tuple(sorted(changes, key=lambda change: change.package_id))


def _validate_dependency_categories(adapter: str, categories: frozenset[str] | None) -> None:
    fixed = {
        "cargo": {"dependencies", "build-dependencies", "dev-dependencies"},
        "pnpm": {"dependencies", "devDependencies", "optionalDependencies", "peerDependencies"},
        "python": {"runtime", "uv:dev"},
    }.get(adapter)
    if categories is None or fixed is None:
        return
    unknown = {
        category for category in categories - fixed
        if not (adapter == "python" and category.partition(":")[0] in {"extra", "group"}
                and category.partition(":")[2])
    }
    if unknown:
        raise IndexValidationError(f"Unknown dependency categories for {adapter}: {', '.join(sorted(unknown))}")
