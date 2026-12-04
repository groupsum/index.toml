"""Fail on new Ruff or ty findings and retire resolved baseline entries."""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tools/quality-baseline.json"
CHECKS = {
    "ruff": ["ruff", "check", "--output-format", "gitlab", "pkgs", "tests", "tools"],
    "ty": [
        "ty",
        "check",
        "--output-format",
        "gitlab",
        "--python-platform",
        "all",
        "pkgs",
        "tests",
        "tools",
    ],
}


def findings(tool: str) -> Counter[str]:
    result = subprocess.run(
        CHECKS[tool], cwd=ROOT, capture_output=True, encoding="utf-8", check=False
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"{tool} exited {result.returncode}: {result.stderr}")
    return Counter(
        f"{Path(row['location']['path']).as_posix()} | {row['check_name']} | {row['description']}"
        for row in json.loads(result.stdout)
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=CHECKS)
    args = parser.parse_args()
    actual = findings(args.tool)
    expected = Counter(json.loads(BASELINE.read_text(encoding="utf-8"))[args.tool])
    for findings_set, action in (
        (actual - expected, "Fix new finding"),
        (expected - actual, "Retire resolved baseline entry"),
    ):
        for diagnostic, count in sorted(findings_set.items()):
            print(f"{action} ({count}): {diagnostic}")
    if actual != expected:
        return 1
    print(f"{args.tool}: {actual.total()} baseline findings, zero changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
