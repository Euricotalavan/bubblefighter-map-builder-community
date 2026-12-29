"""The two artist operations run entirely inside Blender's built-in Python."""

from datetime import datetime
from pathlib import Path
import os
import sys
import tempfile
import tomllib

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from artist import analyze
from picker import choose


def main():
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("请用全新后台进程")
    args = sys.argv[sys.argv.index("--") + 1 :]
    mode = args[0].split("-", 1)[-1]
    pat = {"scan": "*.blend", "preview": "tune.toml"}[mode]
    src = Path(args[1]) if len(args) > 1 and args[1] else choose("Rabbit Kit · 选择 " + pat, pat)
    src = src.resolve(strict=True)
    origin = src
    if mode == "preview":
        if src.suffix.lower() != ".toml" or src.stat().st_size > 32_000_000:
            raise ValueError("请选择 tune.toml")
        name = tomllib.loads(src.read_text("utf-8-sig"))["source"]
        if not isinstance(name, str) or Path(name).name != name or ":" in name:
            raise ValueError("source 必须是原文件名")
        origin = src.parent.parent / name
    if not origin.is_file() or origin.suffix.lower() != ".blend":
        raise ValueError("找不到原始 .blend。请用 01-scan.cmd 重新体检，别移动 tune.toml。")
    if "FINISHED" not in bpy.ops.wm.open_mainfile(
        filepath=str(origin), load_ui=False, use_scripts=False
    ):
        raise ValueError("未能打开 .blend")
    if Path(bpy.data.filepath).resolve() != origin.resolve():
        raise ValueError("打开的文件不符合预期")
    dst = src.parent / ("Rabbit-" + mode + "-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    with tempfile.TemporaryDirectory(prefix=".rabbit-", dir=dst.parent) as tmp:
        analyze(Path(tmp), mode, src)
        if os.path.lexists(dst):
            raise FileExistsError(dst)
        Path(tmp).rename(dst)
    print("报告：", dst / "report.html", flush=True)
    if (dst / "tune.toml").exists():
        print("手动调参：", dst / "tune.toml")
    if (dst / "preview.blend").exists():
        print("副本：", dst / "preview.blend")
    if os.environ.get("RABBIT_NO_OPEN") != "1" and hasattr(os, "startfile"):
        try:
            os.startfile(str(dst / "report.html"))
        except OSError:
            print("请手动打开报告")


if __name__ == "__main__":
    main()
