import hashlib

import pytest

from muzzles.weights import WeightsError, fetch, problems, resolve


def lock_for(**files):
    return {n: {"size": len(b), "sha256": hashlib.sha256(b).hexdigest(), "drive_id": None} for n, b in files.items()}


def test_problems_and_resolve(tmp_path):
    lock = lock_for(**{"a.onnx": b"aaaa", "b.json": b"{}"})
    good, bad = tmp_path / "good", tmp_path / "bad"
    good.mkdir(), bad.mkdir()
    (good / "a.onnx").write_bytes(b"aaaa")
    (good / "b.json").write_bytes(b"{}")
    (bad / "a.onnx").write_bytes(b"aaab")  # same size, different content
    assert problems(good, lock) == []
    assert problems(bad, lock) == ["a.onnx: SHA-256 differs from the lock", "b.json: missing"]
    assert resolve([tmp_path / "nowhere", bad, good], lock, full=True) == good


def test_fetch_copies_from_a_local_bundle(tmp_path):
    lock = lock_for(**{"a.onnx": b"aaaa"})
    src = tmp_path / "deploy"
    src.mkdir()
    (src / "a.onnx").write_bytes(b"aaaa")
    dest = fetch(tmp_path / "weights", lock, local_sources=[src], log=lambda *_: None)
    assert (dest / "a.onnx").read_bytes() == b"aaaa"
    assert not [p for p in dest.iterdir() if p.name.startswith(".")]  # no temporary files left
    assert (dest / "a.onnx").stat().st_mode & 0o044 == 0o044  # readable by the server's user


def test_fetch_refuses_a_corrupt_copy_and_names_the_way_out(tmp_path):
    lock = lock_for(**{"a.onnx": b"aaaa"})
    src = tmp_path / "deploy"
    src.mkdir()
    (src / "a.onnx").write_bytes(b"aaab")
    with pytest.raises(WeightsError, match="MPALA_DRIVE_FOLDER_ID"):
        fetch(tmp_path / "weights", lock, local_sources=[src], log=lambda *_: None)
