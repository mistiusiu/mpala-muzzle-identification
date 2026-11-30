"""Find, verify and fetch the model weights named in `weights.lock.json`.

Three places a weights directory can come from, tried in this order:

1. already in place: the image was built with the weights baked in (CI or a local build);
2. a local copy, such as `models/deploy` written by the Week 4 notebook;
3. Google Drive: the notebook's `MyDrive/MPALA_CLAHE/deploy` folder, shared as
   "anyone with the link can view", downloaded with gdown.

Every file must match the size and SHA-256 in the lock, so a half-finished download or a
retrained model that nobody re-locked is refused instead of silently served.

No Django imports: CI runs this file on its own before `docker build`.

    python demo/backend/muzzles/weights.py verify models/deploy
    python demo/backend/muzzles/weights.py fetch --dest models/deploy --drive-folder <folder id>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

LOCK_PATH = Path(__file__).resolve().parents[1] / "weights.lock.json"


class WeightsError(RuntimeError):
    pass


def load_lock(path: Path = LOCK_PATH) -> dict[str, dict]:
    return json.loads(Path(path).read_text())["files"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def problems(directory: Path, lock: dict[str, dict], full: bool = True) -> list[str]:
    """What is missing or wrong in `directory`; empty when every locked file is present and intact.
    `full=False` checks sizes only (cheap enough for every process start)."""
    found = []
    for name, spec in lock.items():
        p = Path(directory) / name
        if not p.is_file():
            found.append(f"{name}: missing")
        elif p.stat().st_size != spec["size"]:
            found.append(f"{name}: {p.stat().st_size} bytes, expected {spec['size']}")
        elif full and sha256(p) != spec["sha256"]:
            found.append(f"{name}: SHA-256 differs from the lock")
    return found


def resolve(candidates: list[Path], lock: dict[str, dict] | None = None, full: bool = False) -> Path | None:
    """First candidate directory that holds every locked file."""
    lock = lock or load_lock()
    for d in candidates:
        if d and Path(d).is_dir() and not problems(Path(d), lock, full=full):
            return Path(d)
    return None


def _install(src: Path, dest: Path, name: str, spec: dict) -> None:
    """Copy into place atomically, after checking the hash of the copy."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest, prefix=f".{name}.", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        shutil.copyfile(src, tmp_path)
        if sha256(tmp_path) != spec["sha256"]:
            raise WeightsError(f"{name}: SHA-256 of {src} differs from the lock")
        tmp_path.chmod(0o644)  # NamedTemporaryFile is 0600; the server may run as another user
        os.replace(tmp_path, dest / name)
    finally:
        tmp_path.unlink(missing_ok=True)


def _drive_ids(folder_id: str | None, lock: dict[str, dict], log) -> dict[str, str]:
    ids = {name: spec["drive_id"] for name, spec in lock.items() if spec.get("drive_id")}
    missing = [n for n in lock if n not in ids]
    if missing and folder_id:
        import gdown

        log(f"listing Google Drive folder {folder_id}")
        listing = gdown.download_folder(id=folder_id, skip_download=True, quiet=True)
        for f in listing or []:
            name = Path(f.path).name
            if name in lock and name not in ids:
                ids[name] = f.id
    return ids


def fetch(
    dest: Path,
    lock: dict[str, dict] | None = None,
    local_sources: list[Path] = (),
    folder_id: str | None = None,
    log=print,
) -> Path:
    """Make `dest` hold every locked file, copying from `local_sources` or downloading from Drive."""
    lock = lock or load_lock()
    dest = Path(dest)
    todo = {n: s for n, s in lock.items() if problems(dest, {n: s})}
    if not todo:
        log(f"weights already in {dest}")
        return dest

    for name, spec in list(todo.items()):
        for src_dir in local_sources:
            src = Path(src_dir) / name
            if src.is_file() and not problems(Path(src_dir), {name: spec}):
                log(f"{name}: copying from {src_dir}")
                _install(src, dest, name, spec)
                del todo[name]
                break

    if todo:
        ids = _drive_ids(folder_id, todo, log)
        unreachable = [n for n in todo if n not in ids]
        if unreachable:
            raise WeightsError(
                "no source for " + ", ".join(unreachable) + ". Provide a local copy of the Week 4 bundle "
                "(models/deploy; in the container, mount it at /weights-src) or set MPALA_DRIVE_FOLDER_ID "
                "to the Drive folder MyDrive/MPALA_CLAHE/deploy (shared as 'anyone with the link can view')."
            )
        import gdown

        with tempfile.TemporaryDirectory(dir=dest.parent if dest.parent.exists() else None) as tmp:
            for name, spec in todo.items():
                log(f"{name}: downloading from Google Drive ({spec['size'] / 1e6:.1f} MB)")
                out = Path(tmp) / name
                gdown.download(id=ids[name], output=str(out), quiet=True)
                if not out.is_file() or out.stat().st_size != spec["size"]:
                    raise WeightsError(f"{name}: Drive returned {out.stat().st_size if out.is_file() else 0} bytes, "
                                       f"expected {spec['size']} (is the file shared?)")
                _install(out, dest, name, spec)

    left = problems(dest, lock)
    if left:
        raise WeightsError("; ".join(left))
    log(f"weights ready in {dest}")
    return dest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="check a directory against the lock")
    v.add_argument("directory", type=Path)
    f = sub.add_parser("fetch", help="fill a directory from local copies or Google Drive")
    f.add_argument("--dest", type=Path, required=True)
    f.add_argument("--from", dest="sources", type=Path, action="append", default=[])
    f.add_argument("--drive-folder", default=os.environ.get("MPALA_DRIVE_FOLDER_ID"))
    args = ap.parse_args(argv)
    try:
        if args.cmd == "verify":
            found = problems(args.directory, load_lock())
            for line in found:
                print(line)
            print("ok" if not found else "weights do not match the lock")
            return 1 if found else 0
        fetch(args.dest, local_sources=args.sources, folder_id=args.drive_folder)
        return 0
    except WeightsError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
