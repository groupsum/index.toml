import pytest
from index_toml import IndexFile

def test_upgrade_preview_and_write(run_index_cli, tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    index.add_layer("base", order=0)
    index.add_package("library", layer="base", order=0, path="pkgs/library")
    original = index.path.read_bytes()
    expected = index.read()
    expected["schema_version"] = "1.1.0"

    preview = run_index_cli(index.path, "upgrade", "--to", "1.1.0")
    assert preview.returncode == 0, preview.stderr
    assert "1.1.0" in preview.stdout
    assert index.path.read_bytes() == original

    apply = run_index_cli(index.path, "upgrade", "--to", "1.1.0", "--write")
    assert apply.returncode == 0, apply.stderr
    assert index.read() == expected
    upgraded = index.path.read_bytes()
    noop = run_index_cli(index.path, "upgrade", "--to", "1.1.0", "--write")
    assert noop.returncode == 0, noop.stderr
    assert index.path.read_bytes() == upgraded


@pytest.mark.parametrize("version", ["2.0.0", "1.0"])
def test_unsupported_upgrade_preserves_bytes(run_index_cli, tmp_path, version):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    original = index.path.read_bytes()
    result = run_index_cli(index.path, "upgrade", "--to", version, "--write")
    assert result.returncode == 1, result.stderr
    assert index.path.read_bytes() == original


def test_invalid_source_cannot_be_upgraded(run_index_cli, tmp_path):
    path = tmp_path / "index.toml"
    original = b'schema_version = "1.0.0"\nlayers = ['
    path.write_bytes(original)
    result = run_index_cli(path, "upgrade", "--to", "1.1.0", "--write")
    assert result.returncode == 1, result.stderr
    assert path.read_bytes() == original


def test_upgrade_preserves_comments_and_line_endings(tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    original = b'# schema\r\nschema_version = "1.0.0" # keep\r\nlayers = []\r\npackages = []\r\n'
    index.path.write_bytes(original)
    index.upgrade("1.1.0", write=True)
    assert index.path.read_bytes() == original.replace(b"1.0.0", b"1.1.0")


def test_upgrade_rejects_a_stale_plan(tmp_path):
    index = IndexFile(tmp_path / "index.toml")
    index.initialize()
    concurrent = index.path.read_bytes() + b"# concurrent edit\n"

    class ConcurrentWriter:
        def __enter__(self):
            index.path.write_bytes(concurrent)

        def __exit__(self, *_):
            pass

    index._lock = ConcurrentWriter()
    with pytest.raises(ValueError, match="changed while planning"):
        index.upgrade("1.1.0", write=True)
    assert index.path.read_bytes() == concurrent
