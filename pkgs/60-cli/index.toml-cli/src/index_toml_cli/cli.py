"""Command line interface for index validation and CRUD."""

import argparse
import json

from filelock import Timeout
from tomlkit.exceptions import TOMLKitError

from index_toml_core import IndexFile


def _object(value: str) -> dict:
    try:
        result = json.loads(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if not isinstance(result, dict):
        raise argparse.ArgumentTypeError("Expected a JSON object")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="index-toml")
    parser.add_argument("--file", default="pkgs/index.toml")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("validate")
    commands.add_parser("show")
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
            case "show":
                result = index.read()
            case kind:
                if options.action == "list":
                    result = index.list_layers() if kind == "layer" else index.list_packages(options.layer)
                else:
                    method = getattr(index, f"{options.action}_{kind}")
                    result = method(options.id, **getattr(options, "fields", {}))
    except (OSError, ValueError, KeyError, TypeError, Timeout, TOMLKitError) as error:
        parser.exit(1, f"index-toml: {error}\n")
    if result is not None:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0
