"""Standalone environment previews. Nothing here configures a flight session."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Preview:
    tag: str
    asset: str
    size: int
    sha256: str


REPO = "github.com/PetalNet/envgen-team-preview"
PREVIEWS = {
    "field": Preview(
        "field-preview-v1", "EnvGen-Team-Field-Preview.exe", 386365797,
        "36b7afdc5fe1fce868674ff7eae78a6b2ec0eace0edc3779ca4a66c3061a1708",
    ),
}


def directory() -> Path:
    # The installer's DataDir can be shared by every account on the machine.
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache")
    return local / "MRRSimulator" / "previews"


def selected() -> str:
    try:
        name = (directory() / "selected").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return "field"
    if name not in PREVIEWS:
        raise ValueError("unknown saved preview; select one with mrrsim env use NAME")
    return name


def select(name: str) -> None:
    root = directory()
    root.mkdir(parents=True, exist_ok=True)
    (root / "selected").write_text(name, encoding="utf-8")


def executable(preview: Preview) -> Path:
    root = directory() / preview.tag
    root.mkdir(parents=True, exist_ok=True)
    target = root / preview.asset
    if target.is_file():
        with target.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() == preview.sha256:
                print("Verified cached preview.")
                return target
        print("Cached preview failed SHA-256 verification; downloading a fresh copy.")

    command = ["gh", "release", "download", preview.tag, "-R", REPO,
               "--pattern", preview.asset, "--output", "-"]
    try:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE)
    except FileNotFoundError:
        raise ValueError("install GitHub CLI (gh) and run gh auth login before downloading") from None
    print(f"Downloading {preview.asset} ({preview.size / 2**20:.1f} MiB)", flush=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, suffix=".part", delete=False) as handle:
            temp = Path(handle.name)
            digest = hashlib.sha256()
            total, shown = 0, -1
            while chunk := proc.stdout.read(1024 * 1024):
                total += len(chunk)
                if total > preview.size:
                    raise ValueError("preview exceeds pinned size; nothing launched")
                handle.write(chunk)
                digest.update(chunk)
                percent = 100 * total // preview.size
                if sys.stderr.isatty() and shown != percent:
                    bars = percent // 5
                    print(f"\r[{'#' * bars}{'-' * (20-bars)}] {percent:3}%", end="", file=sys.stderr, flush=True)
                    shown = percent
        if proc.wait():
            raise ValueError(f"could not fetch {preview.tag}; check gh auth status, private repository access and release availability")
        if total != preview.size or digest.hexdigest() != preview.sha256:
            raise ValueError("download failed size or SHA-256 verification; nothing launched")
        temp.replace(target)
        return target
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.wait()
        if temp is not None:
            temp.unlink(missing_ok=True)
        if sys.stderr.isatty():
            print(file=sys.stderr)


def launch(name: str) -> None:
    if sys.platform != "win32":
        raise ValueError("environment previews need Windows 10/11 x64 and a DX12 GPU")
    path = executable(PREVIEWS[name])
    print(f"Opening {name} walkthrough. WASD to move, F1-F4 for quality, Alt+F4 to exit.", flush=True)
    subprocess.Popen([str(path)], cwd=path.parent)
