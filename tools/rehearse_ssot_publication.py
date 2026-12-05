"""Qualify and deliver Index artifacts to a disposable loopback registry."""

import hashlib
import json
import subprocess
import sys
from email.parser import BytesParser
from email.policy import default
from http.client import HTTPResponse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import urlopen

from packaging.utils import parse_sdist_filename, parse_wheel_filename


def command(*args: str | Path, cwd: Path | None = None) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True)


def promote(checkout: Path, helper: Path, plan: dict) -> Path:
    """Create real promotion evidence in a disposable clone of the Index checkout."""
    command(
        "git", "clone", "--quiet", "--shared", "--no-checkout", Path.cwd(), checkout
    )
    command("git", "checkout", "--quiet", "--detach", plan["source"], cwd=checkout)
    command("git", "rm", "-rq", ".ssot", cwd=checkout)
    release = f"rel:{plan['members'][-1]['version']}"

    def ssot(*args: str) -> dict:
        return json.loads(command("uv", "run", "--locked", "ssot", *args, cwd=checkout))

    ssot("init", ".", "--repo-id", "repo:index-rehearsal", "--version", release[4:])
    spec = ssot(
        "spec",
        "create",
        ".",
        "--title",
        "Index release rehearsal",
        "--slug",
        "index-release-rehearsal",
        "--body",
        "Exercise every Index distribution.",
    )["document"]["id"]
    feature = "feat:distribution"
    ssot(
        "feature",
        "create",
        ".",
        "--id",
        feature,
        "--title",
        "Index distributions",
        "--claim-tier",
        "T1",
        "--target-lifecycle-stage",
        "active",
        "--horizon",
        "current",
        "--lifecycle-stage",
        "active",
        "--implementation-status",
        "implemented",
        "--spec-ids",
        spec,
    )
    state = json.loads((checkout / ".ssot/registry.json").read_bytes())
    for test, members in zip(
        state["tests"], [plan["members"][:-1], plan["members"][-1:]], strict=True
    ):
        paths = [str(Path(member["path"]) / "tests") for member in members]
        execution = {
            **test["execution"],
            "argv": ["uv", "run", "--locked", "pytest", "-q", *paths],
        }
        ssot(
            "test",
            "update",
            ".",
            "--id",
            test["id"],
            "--test-path",
            paths[0],
            "--execution-json",
            json.dumps(execution),
        )
    ssot(
        "release",
        "add-claim",
        ".",
        "--id",
        release,
        "--claim-ids",
        *(claim["id"] for claim in state["claims"]),
    )
    ssot(
        "release",
        "add-evidence",
        ".",
        "--id",
        release,
        "--evidence-ids",
        *(item["id"] for item in state["evidence"]),
    )
    ssot(
        "boundary", "add-feature", ".", "--id", "bnd:default", "--feature-ids", feature
    )
    ssot("boundary", "freeze", ".", "--boundary-id", "bnd:default")
    report = ".ssot/evidence/index-release-rehearsal.json"
    ssot("spec", "run-tests", ".", "--id", spec, "--evidence-output", report)
    evidence = checkout / report
    proof = json.loads(evidence.read_bytes())
    proof["publication"] = {
        "release_id": release,
        "boundary_ids": ["bnd:default"],
        "registry": "test.pypi.org",
        "distributions": [
            {key: row[key] for key in ("name", "version", "files")}
            for row in plan["members"]
        ],
    }
    assert proof["summary"]["passed"] == len(state["tests"])
    assert proof["summary"]["total"] == len(state["tests"])
    original = json.dumps(
        proof, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    evidence.write_bytes(original)
    for test in state["tests"]:
        ssot("test", "update", ".", "--id", test["id"], "--status", "passing")
    for item in state["evidence"]:
        ssot(
            "evidence",
            "update",
            ".",
            "--id",
            item["id"],
            "--status",
            "passed",
            "--evidence-path",
            report,
        )
    ssot("registry", "sync-statuses", ".")
    ssot("release", "certify", ".", "--release-id", release)
    ssot("release", "promote", ".", "--release-id", release)
    command("git", "add", ".ssot", cwd=checkout)
    command(
        "git",
        "-c",
        "user.name=Index Rehearsal",
        "-c",
        "user.email=rehearsal@example.invalid",
        "commit",
        "--quiet",
        "-m",
        "Promote disposable Index publication scope",
        cwd=checkout,
    )
    promoted = checkout.parent / "promoted"
    invocation = ("uv", "run", "--locked", "python", helper)
    command(*invocation, "build", promoted, cwd=checkout)
    assert (
        json.loads((promoted / "plan.json").read_bytes())["members"] == plan["members"]
    )
    release_check = (*invocation, "release-check", promoted, release)
    for content, error in (
        (None, "FileNotFoundError"),
        (original + b"\n", "Promotion evidence hash differs"),
    ):
        if content is None:
            evidence.unlink()
        else:
            evidence.write_bytes(content)
        rejected = subprocess.run(
            release_check, cwd=checkout, text=True, capture_output=True, check=False
        )
        assert rejected.returncode and error in rejected.stderr, rejected.stderr
        assert not (promoted / "publication.json").exists()
    evidence.write_bytes(original)
    command(*release_check, cwd=checkout)
    print("Missing and altered SSOT evidence blocked qualification.", flush=True)
    return promoted


def rehearse(helper: Path, bundle: Path, dependencies: Path) -> None:
    """Replay the per-project publisher against an instance with no Index files."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("uv_distributions", helper)
    assert spec and spec.loader
    publisher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(publisher)
    plan = json.loads((bundle / "plan.json").read_bytes())
    members = {row["name"]: row for row in plan["members"]}
    files: dict[str, dict[str, bytes]] = {}
    uploads: list[tuple[str, str]] = []
    for wheel in dependencies.glob("*.whl"):
        name, *_ = parse_wheel_filename(wheel.name)
        assert name not in members, f"Index candidate was pre-seeded: {wheel.name}"
        files.setdefault(name, {})[wheel.name] = wheel.read_bytes()

    class Registry(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            mime = BytesParser(policy=default).parsebytes(
                b"Content-Type: "
                + self.headers["Content-Type"].encode()
                + b"\r\n\r\n"
                + self.rfile.read(int(self.headers["Content-Length"]))
            )
            (part,) = [part for part in mime.iter_parts() if part.get_filename()]
            filename = part.get_filename()
            assert filename is not None
            parser = (
                parse_wheel_filename
                if filename.endswith(".whl")
                else parse_sdist_filename
            )
            name, *_ = parser(filename)
            uploads.append((name, filename))
            payload = part.get_payload(decode=True)
            assert isinstance(payload, bytes)
            files.setdefault(name, {})[filename] = payload
            self.send_response(200)
            self.end_headers()

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            parts = self.path.strip("/").split("/")
            if (
                len(parts) == 3
                and parts[0] == "files"
                and parts[2] in files.get(parts[1], {})
            ):
                data = files[parts[1]][parts[2]]
                mime = "application/octet-stream"
            elif len(parts) == 2 and parts[0] == "simple" and parts[1] in files:
                name = parts[1]
                data = "".join(
                    f'<a href="/files/{name}/{filename}">{filename}</a>\n'
                    for filename in files[name]
                ).encode()
                mime = "text/html"
            elif (
                len(parts) == 4
                and parts[0] == "pypi"
                and parts[1] in members
                and parts[1] in files
            ):
                data = json.dumps(
                    {
                        "urls": [
                            {
                                "filename": filename,
                                "digests": {"sha256": hashlib.sha256(raw).hexdigest()},
                                "yanked": False,
                            }
                            for filename, raw in files[parts[1]].items()
                        ]
                    }
                ).encode()
                mime = "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

    run = publisher.run
    with ThreadingHTTPServer(("127.0.0.1", 0), Registry) as server:
        endpoint = f"http://127.0.0.1:{server.server_port}/"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def local_url(url: str) -> str:
            assert url.startswith("https://test.pypi.org/")
            return url.replace("https://test.pypi.org/", endpoint, 1)

        def local_run(
            *argv: str,
            cwd: Path | None = None,
            capture: bool = False,
            env: dict[str, str] | None = None,
        ) -> str:
            args = [
                local_url(arg) if arg.startswith("https://test.pypi.org/") else arg
                for arg in argv
            ]
            if args[:2] in (["uv", "publish"], ["uv", "pip"]):
                if args[:2] == ["uv", "publish"]:
                    assert args[args.index("--publish-url") + 1] == endpoint + "legacy/"
                    args[args.index("--trusted-publishing") + 1] = "never"
                    args += ["--username", "fixture", "--password", "fixture"]
                elif args[2] == "install":
                    assert (
                        args[args.index("--default-index") + 1] == endpoint + "simple/"
                    )
            return run(*args, cwd=cwd, capture=capture, env=env)

        def local_open(url: str, *, timeout: float) -> HTTPResponse:
            return urlopen(local_url(url), timeout=timeout)

        def deliver(name: str) -> None:
            publisher.deliver(bundle, plan["source"], "test.pypi.org", "3.14", name)

        def blocked(name: str, error: type[Exception], diagnostic: str) -> None:
            try:
                deliver(name)
            except error as rejected:
                assert diagnostic in str(rejected), rejected
            else:
                raise AssertionError(
                    f"Expected delivery of {name} to fail: {diagnostic}"
                )
            assert uploads == []

        try:
            with (
                patch.object(publisher, "run", local_run),
                patch.object(publisher, "urlopen", local_open),
            ):
                approval = bundle / "publication.json"
                original = approval.read_bytes()
                approval.unlink()
                blocked(next(iter(members)), FileNotFoundError, "publication.json")
                altered = json.loads(original)
                last = altered["distributions"][-1]
                last["files"][next(iter(last["files"]))] = "0" * 64
                approval.write_text(json.dumps(altered), encoding="utf-8")
                blocked(next(iter(members)), ValueError, "hashes differ")
                approval.write_bytes(original)
                blocked("index-toml", ValueError, "prerequisite")
                print(
                    "Missing approval, altered approval and early facade each made zero uploads.",
                    flush=True,
                )
                for name in members:
                    deliver(name)
                    receipt = json.loads((bundle / "delivery.json").read_bytes())
                    assert [
                        (row["name"], row["registry_install"])
                        for row in receipt["members"]
                    ] == [(name, "passed")]
                for offset, (name, row) in enumerate(members.items()):
                    assert set(uploads[2 * offset : 2 * offset + 2]) == {
                        (name, file) for file in row["files"]
                    }, uploads
                assert len(uploads) == 14 and uploads[-1][0] == "index-toml"
                print(
                    f"Verified 14 ordered uploads, matching hashes and clean installs: {', '.join(members)}",
                    flush=True,
                )

                with TemporaryDirectory(prefix="index-facade-") as directory:
                    scripts = Path(directory) / "venv" / "bin"
                    run("uv", "venv", "--python", "3.14", str(scripts.parent))
                    run(
                        "uv",
                        "pip",
                        "install",
                        "--no-config",
                        "--no-cache",
                        "--only-binary",
                        ":all:",
                        "--default-index",
                        endpoint + "simple/",
                        "--python",
                        str(scripts / "python"),
                        f"index.toml=={members['index-toml']['version']}",
                    )
                    command(sys.executable, "tools/pypi_release.py", "smoke", scripts)
        finally:
            server.shutdown()
            thread.join()


def main(helper: Path, bundle: Path) -> None:
    plan = json.loads((bundle / "plan.json").read_bytes())
    members = plan["members"]
    assert len(members) == 7 and members[-1]["name"] == "index-toml"
    with TemporaryDirectory(prefix="index-release-rehearsal-") as directory:
        root = Path(directory)
        promoted = promote(root / "checkout", helper, plan)
        requirements = root / "runtime.txt"
        command(
            "uv",
            "export",
            "--locked",
            "--all-packages",
            "--no-dev",
            "--no-emit-workspace",
            "--no-hashes",
            "--no-header",
            "--output-file",
            requirements,
        )
        dependencies = root / "dependencies"
        command(
            "uv",
            "run",
            "--no-project",
            "--python",
            "3.14",
            "--with",
            "pip",
            "python",
            "-m",
            "pip",
            "download",
            "--only-binary=:all:",
            "--dest",
            dependencies,
            "--requirement",
            requirements,
        )
        rehearse(helper, promoted, dependencies)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
