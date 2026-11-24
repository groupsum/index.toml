"""Discover pnpm projects and explicitly local package references."""

import json
import sys
from pathlib import Path

import yaml
from index_toml_contracts.workspace import (
    WorkspaceDependency, WorkspaceDiagnostic, WorkspaceMember, WorkspaceSnapshot,
)
if sys.version_info < (3, 11):
    from ._compat.wcmatch import glob
else:
    from wcmatch import glob


class PnpmWorkspaceAdapter:
    name = "pnpm"
    ecosystem = "npm"

    @staticmethod
    def normalize_name(name: str) -> str:
        return name

    def discover(self, root: Path) -> WorkspaceSnapshot:
        root = root.resolve()
        manifest = "pnpm-workspace.yaml"
        try:
            config = yaml.safe_load((root / manifest).read_text(encoding="utf-8"))
            if config is None:
                config = {}
            patterns = config.get("packages", [])
            if not isinstance(patterns, list) or not all(isinstance(pattern, str) for pattern in patterns):
                raise ValueError("Expected a list of workspace package patterns")
            flags = glob.GLOBSTAR | glob.BRACE | glob.EXTGLOB | glob.FORCEUNIX
            included = set()
            excluded = set()
            for pattern in patterns:
                negative = pattern.startswith("!")
                pattern = pattern[1:] if negative else pattern
                pattern = Path(pattern).as_posix()
                if Path(pattern).is_absolute() or Path(pattern).drive or ".." in Path(pattern).parts:
                    raise ValueError(f"Workspace pattern must stay inside the root: {pattern!r}")
                matches = {(root / path).resolve() for path in glob.glob(pattern, root_dir=root, flags=flags)}
                (excluded if negative else included).update(matches)
            directories = {path for path in included - excluded if (path / "package.json").is_file()}
            if (root / "package.json").is_file():
                directories.add(root)
            documents = {}
            members = {}
            by_name = {}
            for directory in sorted(directories):
                path = directory.relative_to(root).as_posix()
                manifest = (directory / "package.json").relative_to(root).as_posix()
                doc = json.loads((root / manifest).read_text(encoding="utf-8"))
                name = doc["name"]
                if not isinstance(name, str) or not name:
                    raise ValueError("Expected a nonempty package name")
                if name in by_name:
                    raise ValueError(f"Ambiguous pnpm package {name!r}: {by_name[name].manifest}")
                member = WorkspaceMember(name, self.normalize_name(name), path, manifest)
                by_name[name] = member
                members[path] = member
                documents[path] = doc

            edges = []
            for member in members.values():
                manifest = member.manifest
                for category in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
                    for name, specifier in sorted(documents[member.path].get(category, {}).items()):
                        target = self._target(root, member, name, specifier, by_name, members)
                        if target is not None:
                            edges.append(WorkspaceDependency(
                                member.path, target.path, category, manifest, f"{name}: {specifier}",
                            ))
            return WorkspaceSnapshot(tuple(members.values()), tuple(edges))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as error:
            return WorkspaceSnapshot(diagnostics=(WorkspaceDiagnostic("pnpm_manifest_error", manifest, str(error)),))

    @staticmethod
    def _target(root, member, name, specifier, by_name, members):
        protocol, _, value = specifier.partition(":")
        if protocol not in {"workspace", "file", "link"}:
            return None
        if protocol != "workspace" or value.startswith(("./", "../")):
            directory = (root / member.path / value).resolve()
            if protocol == "file" and directory.is_file():
                return None
            if not directory.is_relative_to(root) and protocol != "workspace":
                return None
            target = members.get(directory.relative_to(root).as_posix())
        else:
            alias, separator, _ = value.rpartition("@")
            target = by_name.get(alias if separator and alias else name)
        if target is None:
            raise ValueError(f"Unresolved local dependency {name!r} ({specifier})")
        return target
