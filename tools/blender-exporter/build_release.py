"""Build the offline add-on in a temporary directory. No downloads, no client, no private inputs."""

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import compile_core

BASE = Path(__file__).resolve().parent
PILLOW = "pillow-13.0.0-cp311-cp311-win_amd64.whl"
DIGEST = "d7710eb676e9bb68965cb045be0d333b4c0d7f9dfbaa7fbf121385b1588683d3"
SOURCES = (
    "__init__.py",
    "bridge/bridge_scene.py",
    "bridge/create_starter.py",
    "bridge/emit.py",
    "bridge/fast_export.py",
    "bridge/publish_mesh.py",
    "bridge/core/mesh_codec.py",
)
DOCUMENTS = ("README.md", "LICENSE", "THIRD-PARTY.md")
PROHIBITED = (".exe", ".pkn", ".skn", ".wb", ".dds", ".pyc", ".pem", ".key", ".blend1")


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_wheel(path):
    if path.name != PILLOW or checksum(path) != DIGEST:
        raise ValueError(f"Expected {PILLOW} with SHA-256 {DIGEST}")


def vendor(path, root):
    check_wheel(path)
    with zipfile.ZipFile(path) as inp:
        for info in inp.infolist():
            name = info.filename
            if info.is_dir():
                continue
            posix = PurePosixPath(name)
            if posix.is_absolute() or ".." in posix.parts or "\\" in name or ":" in name:
                raise ValueError("Unexpected path in wheel")
            if (
                name.startswith(("PIL/", "pillow.libs/"))
                or "/licenses/" in name
                or name.endswith("/METADATA")
            ):
                dest = root / posix
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes(inp.read(info))
    if not (root / "PIL" / "Image.py").is_file() or not any(root.glob("*/licenses/*")):
        raise ValueError("Required Pillow modules or notices missing")


def starter(blender, root):
    dest = root / "Starter.blend"
    cmd = [
        str(blender),
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "--python-exit-code",
        "7",
        "--python",
        str(root / "bridge/create_starter.py"),
        "--",
        str(dest),
    ]
    subprocess.run(cmd, check=True, cwd=root, timeout=120)
    raw = dest.read_bytes()
    if not raw.startswith(b"BLENDER-v403"):
        raise ValueError("Use the 64-bit version of Blender 4.3.2")
    # A factory scene can save the last file-browser directory. Blank only the matching
    # fixed-length path string, retaining all offsets. Refuse any residual home paths.
    folder = re.compile(rb"(?i)[a-z]:[\\/]Users[\\/][^\0]{1,500}(?=\x00)")
    raw = folder.sub(lambda match: b"//" + bytes(len(match.group()) - 2), raw)
    check = raw.lower()
    if any(
        b in check
        for b in (
            b"users\\",
            b"users/",
            b"/home/",
            b"/users/",
            b"users\\".decode().encode("utf-16-le"),
        )
    ):
        raise ValueError("The practice file contains a machine path")
    dest.write_bytes(raw)


def copy_text(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(src.read_text("utf-8-sig"), encoding="utf-8", newline="\n")


def build(blender, wheel, output):
    if output.suffix.lower() != ".zip" or os.path.lexists(output):
        raise FileExistsError("Use a new .zip name")
    check_wheel(wheel)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="rb-build-", dir=output.parent) as tmp:
        root = Path(tmp) / "RabbitBridge"
        for name in SOURCES:
            copy_text(BASE / "RabbitBridge" / name, root / name)
        for name in DOCUMENTS:
            copy_text(BASE / name, root / name)
        compile_core.build(root / "bridge/core")
        vendor(wheel, root / "bridge/vendor")
        starter(blender, root)
        pack = Path(tmp) / "package.zip"
        with zipfile.ZipFile(pack, "x") as z:
            for f in sorted(root.rglob("*")):
                if f.is_dir():
                    continue
                arc = f.relative_to(root.parent).as_posix()
                if f.is_symlink() or f.suffix.lower() in PROHIBITED or "__pycache__" in f.parts:
                    raise ValueError("Not an add-on component: " + arc)
                if f.suffix == ".blend" and f != root / "Starter.blend":
                    raise ValueError("Unexpected map")
                data = f.read_bytes()
                if f.suffix == ".py":
                    compile(data, arc, "exec")
                if "vendor" not in f.parts and re.search(
                    rb"(?i)[a-z]:[\\/]users[\\/]|/users/|/home/|BEGIN [A-Z ]*PRIVATE KEY", data
                ):
                    raise ValueError("Personal path or sensitive content in " + arc)
                item = zipfile.ZipInfo(arc, date_time=(2026, 12, 29, 0, 0, 0))
                item.external_attr = 0o100644 << 16
                item.create_system = 3
                z.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
        with zipfile.ZipFile(pack) as z:
            if z.testzip() or "RabbitBridge/__init__.py" not in z.namelist():
                raise ValueError("ZIP readback failed")
            print("ZIP entries:", len(z.namelist()))
        # Windows rename fails rather than replacing a pre-existing file.
        if os.path.lexists(output):
            raise FileExistsError(output)
        pack.rename(output)
    print(checksum(output), output.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for option in ("blender", "wheel", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    build(
        args.blender.resolve(strict=True), args.wheel.resolve(strict=True), args.output.absolute()
    )
