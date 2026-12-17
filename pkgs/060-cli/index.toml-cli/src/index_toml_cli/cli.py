"""Command line interface for index validation and CRUD."""

import argparse
import json
from datetime import date, datetime, time
from dataclasses import asdict
from pathlib import Path

from portalocker.exceptions import LockException
from tomlkit.exceptions import TOMLKitError

from index_toml_core import IndexFile
from index_toml_core.workspace import check_workspace, sync_workspace

from .adapters import ADAPTERS


def _object(value: str) -> dict:
    try:
        result = json.loads(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if not isinstance(result, dict):
        raise argparse.ArgumentTypeError("Expected a JSON object")
    return result


def _json_toml_scalar(value):
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    raise TypeError(f"Cannot represent {type(value).__name__} as JSON")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="index-toml")
    parser.add_argument("--file", help="index path (defaults to ./index.toml or the legacy pkgs/index.toml)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("validate")
    commands.add_parser("show")
    commands.add_parser("discover", help="report v2 manifest paths and layout differences without writing")
    commands.add_parser("resolve", help="show the validated catalog including manifest dependencies")
    upgrade = commands.add_parser("upgrade", help="preview a forward schema upgrade")
    upgrade.add_argument("--to", required=True)
    upgrade.add_argument("--write", action="store_true", help="apply the validated upgrade")
    check = commands.add_parser("check", help="compare the index with workspace manifests")
    check.add_argument("--workspace-root", required=True, type=Path)
    check.add_argument("--adapter", required=True, choices=sorted(ADAPTERS))
    check.add_argument("--format", choices=("text", "json"), default="text")
    sync = commands.add_parser("sync", help="preview updates to existing workspace records")
    sync.add_argument("--workspace-root", required=True, type=Path)
    sync.add_argument("--adapter", required=True, choices=sorted(ADAPTERS))
    sync.add_argument("--format", choices=("text", "json"), default="text")
    sync.add_argument("--dependency-category", action="append", metavar="CATEGORY")
    sync.add_argument("--write", action="store_true")
    for kind in ("layer", "package"):
        actions = commands.add_parser(kind).add_subparsers(dest="action", required=True)
        listing = actions.add_parser("list")
        if kind == "package":
            listing.add_argument("--layer")
        for action in ("get", "add", "update", "delete"):
            command = actions.add_parser(action)
            command.add_argument("id")
            if action in ("add", "update"):
                command.add_argument("fields", type=_object, metavar="JSON")

    options = parser.parse_args(argv)
    index = IndexFile(options.file)
    result = None
    try:
        match options.command:
            case "init":
                index.initialize()
            case "validate":
                index.read()
                result = {"valid": True}
            case "resolve":
                result = index.resolved()
            case "discover":
                result = index.discover()
            case "show":
                result = index.read()
            case "upgrade":
                result = index.upgrade(options.to, write=options.write)
            case "sync":
                report = sync_workspace(
                    index, options.workspace_root, ADAPTERS[options.adapter](), write=options.write,
                    dependency_categories=(
                        frozenset(options.dependency_category) if options.dependency_category else None
                    ),
                )
                if options.format == "json":
                    print(json.dumps({"ok": report.ok, **asdict(report)}, indent=2))
                else:
                    for item in (*report.changes, *report.blockers):
                        print(f"{item.code} {item.package_id or item.identity}: {item.expected!r} -> {item.actual!r}")
                    for item in report.diagnostics:
                        print(f"{item.code} {item.manifest}: {item.message}")
                    if report.ok:
                        print("Applied workspace updates" if report.written else (
                            "Preview of workspace updates" if report.changes else "Workspace matches the index"
                        ))
                return 0 if report.ok else 1
            case "check":
                report = check_workspace(index, options.workspace_root, ADAPTERS[options.adapter]())
                if options.format == "json":
                    print(json.dumps({
                        "adapter": report.adapter, "ecosystem": report.ecosystem,
                        "ok": report.ok,
                        "differences": [asdict(item) for item in report.differences],
                        "diagnostics": [asdict(item) for item in report.diagnostics],
                    }, indent=2, ensure_ascii=False))
                elif report.ok:
                    print(f"{report.adapter}: workspace matches the index")
                else:
                    for item in report.diagnostics:
                        print(f"{item.code} {item.manifest}: {item.message}")
                    for item in report.differences:
                        location = item.manifest or item.actual or item.expected or ""
                        print(f"{item.code} {item.package_id or item.identity} ({location}) "
                              f"expected={item.expected!r} actual={item.actual!r}")
                return 0 if report.ok else 1
            case kind:
                if options.action == "list":
                    result = index.list_layers() if kind == "layer" else index.list_packages(options.layer)
                else:
                    method = getattr(index, f"{options.action}_{kind}")
                    result = method(options.id, **getattr(options, "fields", {}))
    except (OSError, ValueError, KeyError, TypeError, LockException, TOMLKitError) as error:
        parser.exit(1, f"index-toml: {error}\n")
    if result is not None:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=_json_toml_scalar))
    return 0
