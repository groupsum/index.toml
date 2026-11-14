"""Compare adapter snapshots with declared package identities and edges."""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from index_toml_contracts.workspace import (
    WorkspaceAdapter, WorkspaceDependency, WorkspaceDiagnostic, WorkspaceMember,
)

from . import IndexFile


@dataclass(frozen=True)
class WorkspaceDifference:
    code: str
    package_id: str | None = None
    identity: str | None = None
    manifest: str | None = None
    expected: str | tuple[str, ...] | None = None
    actual: str | tuple[str, ...] | None = None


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
    document = index.read()
    snapshot = adapter.discover(root.resolve())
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
