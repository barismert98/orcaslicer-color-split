#!/usr/bin/env python
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build Color_Split-<version>_any.whl with LF line endings in its METADATA.

    build_wheel.py [--outdir DIR]

OrcaSlicer's METADATA parser keeps a trailing CR, which would end up in the installed plugin's
name and version; on Windows the build writes CRLF. So every wheel that reaches OrcaSlicer is
built here, never with a bare `python -m build`: into release/ for a release, or with
`--outdir dist` for a wheel to try or install before one.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

RELEASE_FOLDER = "release"


def _hash(data: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()


def normalize_wheel(source: Path, target: Path) -> None:
    """Copy wheel ``source`` to ``target``: METADATA and RECORD with LF, RECORD's hashes updated."""
    with zipfile.ZipFile(source) as z:
        files = {i.filename: z.read(i) for i in z.infolist()}
    meta = next(n for n in files if n.endswith(".dist-info/METADATA"))
    record = next(n for n in files if n.endswith(".dist-info/RECORD"))
    files[meta] = files[meta].replace(b"\r\n", b"\n")
    lines = []
    for line in files[record].decode("utf-8").splitlines():
        name = line.split(",", 1)[0]
        lines.append(f"{name},{_hash(files[name])},{len(files[name])}" if name != record else f"{name},,")
    files[record] = ("\n".join(lines) + "\n").encode("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def build(root: Path, outdir: Path) -> Path:
    """Build the project at ``root`` and return its normalized wheel in ``outdir``."""
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    target = outdir / f"Color_Split-{version}_any.whl"
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", tmp], cwd=root, check=True)
        normalize_wheel(next(Path(tmp).glob("*.whl")), target)
    return target


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--outdir", type=Path, default=root / RELEASE_FOLDER,
                        help="folder for the wheel (default: release)")
    print(build(root, parser.parse_args().outdir.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
