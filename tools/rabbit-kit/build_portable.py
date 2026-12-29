"""Build an offline Windows x64 kit. Only this explicit --fetch step uses the network."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

ROOT = Path(__file__).resolve().parent
PIN = "6daea4695c48338363b08022d2fb15deaef6ac09"
PY = "python-3.11.9-embed-amd64.zip"
NP = "numpy-1.26.4-cp311-cp311-win_amd64.whl"
PIL = "pillow-13.0.0-cp311-cp311-win_amd64.whl"
DEPENDENCIES = {
    PY: "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b",
    NP: "cd25bcecc4974d09257ffcd1f098ee778f7834c3ad767fe5db785be9a4aa9cb2",
    PIL: "d7710eb676e9bb68965cb045be0d333b4c0d7f9dfbaa7fbf121385b1588683d3",
    "meshoptimizer/meshoptimizer.h": "c896a6d31dae787202172098e560eeef7780519e5ca085cf1a03e3f07ef0bb8a",
    "meshoptimizer/simplifier.cpp": "a92aca2fa4a0e8e1aca91dbdd23b1c92a1ec2ff748a0827ce47cc8fb940477e8",
    "meshoptimizer/LICENSE.md": "e4a26033e3551fb2722888949fbb41e77aee628e8e8f04dcffeee301aa7e5634",
}
SOURCES = (
    "rabbit.py windows_launcher.py artist.py publish_mesh.py workspace.py settings.py geometry.py reduce_mesh.py "
    "inspection.py save_static.py bridge_scene.py fast_export.py emit.py create_starter.py "
    "core/engine.py core/map_presentation.py core/mesh_codec.py core/native_effects_pipeline.py "
    "core/native_environment_pipeline.py core/native_features.py core/native_library.py core/native_minimap.py "
    "core/per_exit_walls.py core/wb_codec.py core/x_header.py core/x_native.py core/assets/profile.json "
    "README.md LICENSE THIRD-PARTY.md START.txt build_portable.py tests/smoke.py picker.py lite.py LITE.txt"
).split()
LAUNCHERS = (
    "00-demo 01-scan 02-preview 03-extract 04-analyze 05-optimize 06-static 07-export".split()
)
BATCH = r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0windows_launcher.py" "%~n0" "%~1"
set "rc=%ERRORLEVEL%"
if not "%RABBIT_NO_PAUSE%"=="1" pause
exit /b %rc%
"""
CLI = r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
"%~dp0runtime\python.exe" -B -X utf8 "%~dp0rabbit.py" %*
exit /b %ERRORLEVEL%
"""


LITE = r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if not defined BLENDER_EXE if exist "%~dp0blender.txt" set /p "BLENDER_EXE="<"%~dp0blender.txt"
if not defined BLENDER_EXE set "BLENDER_EXE=%ProgramFiles%\Blender Foundation\Blender 4.3\blender.exe"
if not exist "%BLENDER_EXE%" goto missing
for %%I in ("%BLENDER_EXE%") do if /I not "%%~nxI"=="blender.exe" goto missing
"%BLENDER_EXE%" --background --factory-startup --disable-autoexec --python-exit-code 7 --python "%~dp0lite.py" -- "%~n0" "%~1"
set "rc=%ERRORLEVEL%"
goto done
:missing
echo 找不到 Blender。请把 blender.exe 的完整路径写在本目录的 blender.txt，不加引号。详见 START.txt。
set "rc=2"
:done
if not "%RABBIT_NO_PAUSE%"=="1" pause
exit /b %rc%
"""


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def url(name):
    if name == PY:
        return "https://www.python.org/ftp/python/3.11.9/" + PY
    if name in (NP, PIL):
        project, version = name.split("-")[:2]
        with urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=45) as stream:
            choices = json.load(stream)["urls"]
        result = next(
            i["url"]
            for i in choices
            if i["filename"] == name and i["digests"]["sha256"] == DEPENDENCIES[name]
        )
        if not result.startswith("https://files.pythonhosted.org/"):
            raise ValueError(result)
        return result
    return (
        f"https://raw.githubusercontent.com/zeux/meshoptimizer/{PIN}/"
        + ("" if name.endswith(".md") else "src/")
        + Path(name).name
    )


def verify(base, fetch):
    for name, sha in DEPENDENCIES.items():
        item = base / name
        if not item.is_file() and fetch:
            item.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(url(name), timeout=120) as stream:
                data = stream.read(50_000_000)
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("下载校验失败 " + name)
            with item.open("xb") as f:
                f.write(data)
        if not item.is_file() or digest(item) != sha:
            raise ValueError("缺少或校验失败：" + name)


def unpack(path, dest):
    with ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            rel = PurePosixPath(info.filename)
            if (
                rel.is_absolute()
                or ".." in rel.parts
                or "\\" in info.filename
                or ":" in info.filename
            ):
                raise ValueError(rel)
            if path.name == NP:
                if rel.parts[0] not in ("numpy", "numpy.libs", "numpy-1.26.4.dist-info"):
                    continue
                if set(rel.parts) & {"tests", "benchmarks", "__pycache__"} or rel.suffix == ".pyc":
                    continue
            if path.name == PIL and rel.parts[0] not in ("PIL", "pillow-13.0.0.dist-info"):
                continue
            p = dest / rel
            p.parent.mkdir(exist_ok=True, parents=True)
            with p.open("xb") as stream:
                stream.write(z.read(info))


def compile_dll(deps, root, compiler):
    dst = root / "lib"
    dst.mkdir()
    src = deps / "meshoptimizer"
    subprocess.run(
        [
            compiler,
            "-std=c++11",
            "-O3",
            "-DNDEBUG",
            "-shared",
            "-static",
            "-static-libgcc",
            "-static-libstdc++",
            # Stable output across different absolute build paths; retain normal ASLR.
            "-Wl,--no-insert-timestamp,--image-base,0x32ec20000",
            "-s",
            str(src / "simplifier.cpp"),
            "-o",
            str(dst / "mesh-reduce.dll"),
        ],
        check=True,
    )
    shutil.copyfile(src / "LICENSE.md", dst / "meshoptimizer-LICENSE.md")


def demo(blender, root):
    dest = root / "Starter.blend"
    subprocess.run(
        [
            blender,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "7",
            "--python",
            root / "create_starter.py",
            "--",
            dest,
        ],
        cwd=root,
        check=True,
        timeout=120,
    )
    data = dest.read_bytes()
    if not data.startswith(b"BLENDER-v403"):
        raise ValueError("练习场请用 Blender 4.3.2 生成")
    pattern = re.compile(rb"(?i)[a-z]:[\\/]Users[\\/][^\0]{1,500}(?=\x00)")
    # Scrub file-browser paths from this programmatically generated, uncompressed sample only.
    data = pattern.sub(lambda m: b"//" + bytes(len(m.group()) - 2), data)
    if any(
        key in data.lower()
        for key in (b"users\\", b"users/", b"/home/", b".codex", b".git/", b"\\documents\\")
    ):
        raise ValueError("练习场含有本地路径")
    dest.write_bytes(data)
    subprocess.run(
        [
            root / "runtime/python.exe",
            "-X",
            "utf8",
            "-B",
            root / "rabbit.py",
            "extract",
            dest,
            "--id",
            "900",
            "--out",
            root / "example",
            "--blender",
            blender,
        ],
        cwd=root,
        check=True,
        timeout=120,
    )


def archive(root, dest):
    files = sorted(f for f in root.rglob("*") if f.is_file())
    for p in files:
        if p.suffix.lower() in (".pyc", ".pkn", ".pdb", ".blend1", ".bat") or p.is_symlink():
            raise ValueError("意外打包项 " + str(p.relative_to(root)))
    sums = "".join(digest(p) + "  " + p.relative_to(root).as_posix() + "\n" for p in files)
    (root / "MANIFEST.sha256").write_text(sums, encoding="utf8", newline="\n")
    with ZipFile(dest, "x", compression=ZIP_DEFLATED) as z:
        for p in [*files, root / "MANIFEST.sha256"]:
            item = ZipInfo(
                root.name + "/" + p.relative_to(root).as_posix(), date_time=(2026, 1, 1, 0, 0, 0)
            )
            z.writestr(item, p.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=6)
    with ZipFile(dest) as z:
        if z.testzip() is not None:
            raise ValueError("ZIP CRC 校验未通过")
    print("SHA256", digest(dest), "bytes", dest.stat().st_size, len(files) + 1, "files")


def build(args):
    if sys.version_info < (3, 11) or os.name != "nt":
        raise RuntimeError("需要 Windows x64 和 Python 3.11+")
    if os.path.lexists(args.out) or args.out.suffix.lower() != ".zip":
        raise ValueError("请指定新的 ZIP 路径")
    if args.lite:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent, prefix="lite-") as temp:
            dest = Path(temp).resolve() / "RabbitKit-Artist"
            dest.mkdir()
            for f in ("lite.py", "artist.py", "picker.py", "LICENSE"):
                shutil.copyfile(ROOT / f, dest / f)
            shutil.copyfile(ROOT / "LITE.txt", dest / "START.txt")
            for f in ("01-scan.cmd", "02-preview.cmd"):
                (dest / f).write_text(LITE, encoding="utf8", newline="\r\n")
            bundle = Path(temp) / "artist.zip"
            archive(dest, bundle)
            bundle.rename(args.out)
        return
    if not args.deps or not args.blender:
        raise ValueError("完整版需要 --deps 和 --blender")
    deps = args.deps.resolve()
    verify(deps, args.fetch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent, prefix="build-") as temp:
        root = Path(temp).resolve() / "RabbitKit"
        root.mkdir()
        for rel in SOURCES:
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, path)
        for name in LAUNCHERS:
            (root / (name + ".cmd")).write_text(BATCH, encoding="ascii", newline="\r\n")
        (root / "rabbit.cmd").write_text(CLI, encoding="ascii", newline="\r\n")
        unpack(deps / PY, root / "runtime")
        unpack(deps / NP, root / "runtime")
        unpack(deps / PIL, root / "vendor")
        compile_dll(deps, root, args.compiler)
        demo(args.blender.resolve(strict=True), root)
        bundle = Path(temp) / "built.zip"
        archive(root, bundle)
        bundle.rename(args.out)
    print(args.out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="从本目录源代码构建独立 Windows 便携版，不从编辑器复制代码。"
    )
    parser.add_argument(
        "--lite", action="store_true", help="只打包 Blender 脚本 01、02，不含二进制依赖"
    )
    parser.add_argument("--deps", type=Path)
    parser.add_argument(
        "--fetch", action="store_true", help="从官方源下载缺少的固定版本输入，检查 SHA-256"
    )
    parser.add_argument("--blender", type=Path)
    parser.add_argument("--compiler", default="g++")
    parser.add_argument("--out", required=True, type=Path)
    build(parser.parse_args())
