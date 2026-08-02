from pathlib import Path
import hashlib
import subprocess

import pytest

from backend.app.storage.local import LocalFileStore


def test_publish_is_atomic_and_records_file_metadata(tmp_path: Path) -> None:
    source = tmp_path / "source.csv"
    source.write_bytes(b"a,b\n1,2\n")
    store = LocalFileStore(tmp_path / "store")

    token, metadata = store.publish(source, "artifacts/one.csv")

    assert token.final_path.read_bytes() == source.read_bytes()
    assert token.temporary_path is None
    assert metadata["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert metadata["byte_size"] == 8
    assert metadata["mime_type"]
    store.compensate_publish(token)
    assert not token.final_path.exists()


@pytest.mark.parametrize("key", ["", "/absolute", "C:/drive", "//server/share", "a\\b", "../a", "a/../b", "a//b", "./a"])
def test_storage_key_rejects_non_posix_relative_paths(tmp_path: Path, key: str) -> None:
    store = LocalFileStore(tmp_path / "store")
    with pytest.raises(ValueError, match="invalid_storage_key"):
        store.get_path(key)


def test_storage_key_rejects_symlink_parent(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "store")
    store.root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = store.root / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"symlink unavailable: {error}")
    with pytest.raises(ValueError, match="storage_escape"):
        store.exists("linked/file.txt")


def test_storage_key_rejects_symlink_leaf_and_publish_never_overwrites(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "store")
    store.root.mkdir()
    outside = tmp_path / "outside.bin"; outside.write_bytes(b"outside")
    link = store.root / "leaf.bin"
    try:
        link.symlink_to(outside)
    except OSError as error:
        pytest.skip(f"symlink unavailable: {error}")
    with pytest.raises(ValueError, match="storage_escape"):
        store.get_path("leaf.bin")
    source = tmp_path / "source.bin"; source.write_bytes(b"new")
    store.publish(source, "immutable.bin")
    with pytest.raises(FileExistsError, match="publish_failed"):
        store.publish(source, "immutable.bin")


def test_storage_key_rejects_windows_junction_parent(tmp_path: Path) -> None:
    if __import__("os").name != "nt":
        pytest.skip("junctions are Windows-specific")
    store = LocalFileStore(tmp_path / "store")
    store.root.mkdir()
    outside = tmp_path / "outside"; outside.mkdir()
    junction = store.root / "junction"
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        pytest.skip(f"junction unavailable: {result.stderr or result.stdout}")
    with pytest.raises(ValueError, match="storage_escape"):
        store.exists("junction/file.bin")


def test_compensation_does_not_delete_replaced_final(tmp_path: Path) -> None:
    source = tmp_path / "source.bin"; source.write_bytes(b"original")
    store = LocalFileStore(tmp_path / "store")
    token, _ = store.publish(source, "immutable.bin")
    token.final_path.write_bytes(b"replacement")
    with pytest.raises(ValueError, match="compensation_failed"):
        store.compensate_publish(token)
    assert token.final_path.read_bytes() == b"replacement"


def test_large_file_compensation_uses_chunked_hashing(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "large.bin"; source.write_bytes(b"x" * (3 * 1024 * 1024 + 7))
    store = LocalFileStore(tmp_path / "store")
    token, _ = store.publish(source, "large.bin")
    reads = []
    original_open = Path.open
    def tracked_open(path, *args, **kwargs):
        handle = original_open(path, *args, **kwargs)
        if path == token.final_path:
            original_read = handle.read
            handle.read = lambda size=-1: (reads.append(size), original_read(size))[1]
        return handle
    monkeypatch.setattr(Path, "open", tracked_open)
    store.compensate_publish(token)
    assert len(reads) > 1 and all(size == 1024 * 1024 for size in reads[:-1])


def test_same_directory_producer_move_is_atomic_and_compensatable(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "store")
    producer = store.root / "producer"; producer.mkdir(parents=True)
    source = producer / "render.tmp"; source.write_bytes(b"rendered")
    token, _ = store.publish(source, "producer/final.png", move_source=True)
    assert not source.exists() and token.final_path.read_bytes() == b"rendered"
    store.compensate_publish(token)
    assert not token.final_path.exists()


def test_default_publish_preserves_source_and_move_rejects_external_or_link(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "store")
    external = tmp_path / "external.bin"; external.write_bytes(b"x")
    store.publish(external, "producer/copied.bin")
    assert external.exists()
    with pytest.raises(ValueError, match="storage_escape"):
        store.publish(external, "producer/moved.bin", move_source=True)
    producer = store.root / "producer"; producer.mkdir(exist_ok=True)
    target = producer / "target.bin"; target.write_bytes(b"x")
    link = producer / "link.bin"
    try:
        link.symlink_to(target)
    except OSError as error:
        pytest.skip(f"symlink unavailable: {error}")
    with pytest.raises(ValueError):
        store.publish(link, "producer/link-final.bin", move_source=True)


def test_save_is_atomic_and_does_not_overwrite_by_default(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "store")
    source = tmp_path / "source.bin"
    source.write_bytes(b"first")
    path = Path(store.save(str(source), "saved.bin"))
    assert path.read_bytes() == b"first"

    source.write_bytes(b"second")
    with pytest.raises(FileExistsError, match="save_failed"):
        store.save(str(source), "saved.bin")
    assert path.read_bytes() == b"first"
    store.save(str(source), "saved.bin", replace=True)
    assert path.read_bytes() == b"second"


def test_delete_is_stable_for_missing_directory_and_symlink(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path / "store")
    store.root.mkdir()
    directory = store.root / "directory"
    directory.mkdir()
    assert store.delete("missing.bin") is False
    assert store.delete("directory") is False

    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    link = store.root / "link.bin"
    try:
        link.symlink_to(outside)
    except OSError as error:
        pytest.skip(f"symlink unavailable: {error}")
    assert store.delete("link.bin") is False
    assert outside.exists()
