"""Shared types for read-only workspace discovery."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class WorkspaceMember:
    name: str
    identity: str
    path: str
    manifest: str


@dataclass(frozen=True)
class WorkspaceDependency:
    source: str
    target: str
    category: str
    manifest: str
    declaration: str
    condition: str | None = None


@dataclass(frozen=True)
class WorkspaceDiagnostic:
    code: str
    manifest: str
    message: str


@dataclass(frozen=True)
class WorkspaceSnapshot:
    members: tuple[WorkspaceMember, ...] = ()
    dependencies: tuple[WorkspaceDependency, ...] = ()
    diagnostics: tuple[WorkspaceDiagnostic, ...] = ()


class WorkspaceAdapter(Protocol):
    name: str
    ecosystem: str

    def normalize_name(self, name: str) -> str: ...

    def discover(self, root: Path) -> WorkspaceSnapshot: ...
