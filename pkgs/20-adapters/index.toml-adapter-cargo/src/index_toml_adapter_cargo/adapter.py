"""Discover Cargo workspace members and path dependencies from manifests."""

from collections import deque
from pathlib import Path

from index_toml_contracts import read_workspace_toml
from index_toml_contracts.workspace import (
    WorkspaceDependency, WorkspaceDiagnostic, WorkspaceMember, WorkspaceSnapshot,
)


def _dependencies(doc):
    tables = [(None, doc), *sorted(doc.get("target", {}).items())]
    for condition, table in tables:
        for category in ("dependencies", "build-dependencies", "dev-dependencies"):
            for alias, declaration in sorted(table.get(category, {}).items()):
                if isinstance(declaration, dict):
                    yield condition, category, alias, declaration


class CargoWorkspaceAdapter:
    name = "cargo"
    ecosystem = "cargo"

    @staticmethod
    def normalize_name(name: str) -> str:
        return name

    def discover(self, root: Path) -> WorkspaceSnapshot:
        root = root.resolve()
        manifest = "Cargo.toml"
        try:
            root_doc = read_workspace_toml(root / manifest)
            if "workspace" not in root_doc and "package" not in root_doc:
                raise ValueError("Expected a Cargo package or workspace")
            workspace = root_doc.get("workspace", {})
            excluded = {
                path.resolve() for pattern in workspace.get("exclude", []) for path in root.glob(pattern)
            }
            directories = {
                path.resolve() for pattern in workspace.get("members", [])
                for path in root.glob(pattern) if path.is_dir()
            } - excluded
            if "package" in root_doc:
                directories.add(root)
            pending = deque(sorted(directories))
            members = {}
            local_dependencies = []
            identities = {}
            while pending:
                directory = pending.popleft()
                if directory in members:
                    continue
                manifest = (directory / "Cargo.toml").relative_to(root).as_posix()
                doc = root_doc if directory == root else read_workspace_toml(root / manifest)
                package = doc["package"]
                owner = package.get("workspace")
                if directory != root and (
                    "workspace" in doc or (owner is not None and (directory / owner).resolve() != root)
                ):
                    raise ValueError("Package belongs to a different Cargo workspace")
                name = package["name"]
                if not isinstance(name, str) or not name:
                    raise ValueError("Expected a nonempty Cargo package name")
                if name in identities:
                    raise ValueError(f"Ambiguous Cargo package {name!r}: {identities[name]}")
                identities[name] = manifest
                member = WorkspaceMember(name, self.normalize_name(name), directory.relative_to(root).as_posix(), manifest)
                members[directory] = member
                for condition, category, alias, declaration in _dependencies(doc):
                    base = directory
                    source_manifest = manifest
                    dependency = declaration
                    if declaration.get("workspace") is True:
                        dependency = workspace["dependencies"][alias]
                        base = root
                        source_manifest = "Cargo.toml"
                    if not isinstance(dependency, dict) or "path" not in dependency:
                        continue
                    target = (base / dependency["path"]).resolve()
                    if target.is_relative_to(root) and target not in excluded:
                        pending.append(target)
                        local_dependencies.append((
                            member, target, dependency.get("package", alias), condition,
                            category, alias, source_manifest,
                        ))

            edges = []
            for member, target_path, name, condition, category, alias, source_manifest in local_dependencies:
                target = members[target_path]
                if target.name != name:
                    manifest = member.manifest
                    raise ValueError(f"Cargo dependency {alias!r} expects {name!r} at {target.path!r}")
                edges.append(WorkspaceDependency(
                    member.path, target.path, category, source_manifest, alias, condition,
                ))
            return WorkspaceSnapshot(tuple(sorted(members.values(), key=lambda member: member.path)), tuple(edges))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            return WorkspaceSnapshot(diagnostics=(WorkspaceDiagnostic("cargo_manifest_error", manifest, str(error)),))
