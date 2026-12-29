"""Windows drag-and-drop entrypoints. The command line itself stays non-interactive."""

from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from picker import choose


def main():
    cmd = sys.argv[1].split("-", 1)[-1]
    kind = {
        "scan": "*.blend",
        "preview": "tune.toml",
        "extract": "*.blend",
        "analyze": "map.toml",
        "optimize": "map.toml",
        "export": "map.toml",
        "static": "map.toml",
    }
    options = []
    if cmd == "demo":
        cmd = "optimize"
        src = ROOT / "example" / "map.toml"
    else:
        pattern = kind[cmd]
        src = (
            Path(sys.argv[2])
            if len(sys.argv) > 2 and sys.argv[2]
            else choose("Rabbit Kit · 选择 " + pattern, pattern)
        )
    src = src.resolve(strict=True)
    if cmd in ("extract", "scan", "preview", "static"):
        default = (
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Blender Foundation/Blender 4.3/blender.exe"
        )
        hint = ROOT / "blender.txt"
        if hint.is_file() and hint.stat().st_size < 4096:
            given = Path(hint.read_text("utf-8-sig").strip().strip('"'))
            if given.is_absolute() and given.is_file() and given.name.lower() == "blender.exe":
                options += ["--blender", given]
        if not options and not default.is_file() and not os.environ.get("BLENDER_EXE"):
            exe = choose(
                "请选择 Blender 4.3 的 blender.exe（可以把路径填到 blender.txt）", "blender.exe"
            )
            if exe.name.lower() != "blender.exe":
                raise ValueError("仅接受 blender.exe")
            options += ["--blender", exe]
    name = cmd
    if cmd == "static":
        cmd = "optimize"
        options.append("--save-blend")
    dst = (src if src.is_dir() else src.parent) / (
        "Rabbit-" + name + "-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    )
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(ROOT / "rabbit.py"),
            cmd,
            src,
            "--out",
            dst,
            *options,
        ]
    )
    if result.returncode:
        return result.returncode
    if os.environ.get("RABBIT_NO_OPEN") != "1":
        try:
            os.startfile(str(dst / "report.html" if (dst / "report.html").is_file() else dst))
        except OSError:
            print("请手动打开", dst)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as e:
        print("Rabbit Kit |", e, file=sys.stderr)
        sys.exit(2)
