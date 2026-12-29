"""Offline black-box tests. Run on an unpacked portable ZIP. No game or server."""

from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile


def sha(f):
    with f.open("rb") as s:
        return hashlib.file_digest(s, "sha256").hexdigest()


def sums(path, name):
    for row in (path / name).read_text("utf8").splitlines():
        sig, rel = row.split("  ", 1)
        item = (path / rel).resolve()
        assert item.is_relative_to(path.resolve()) and sha(item) == sig, rel


def data(p):
    return json.loads(p.read_bytes())


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--kit", type=Path, default=Path(__file__).resolve().parents[1])
    a.add_argument("--blender", type=Path)
    args = a.parse_args()
    kit = args.kit.resolve(strict=True)
    if sys.flags.optimize:
        raise RuntimeError("Tests require Python assertions")
    exe = kit / "runtime/python.exe"
    assert exe.exists(), "Test the extracted release, not the source directory"
    sums(kit, "MANIFEST.sha256")
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"PYTHONHOME", "PYTHONPATH", "RABBIT_DEBUG", "BLENDER_EXE"}
    }
    env.update(RABBIT_NO_OPEN="1", RABBIT_NO_PAUSE="1")
    with tempfile.TemporaryDirectory(prefix="rabbit 测试-") as tmp:
        base = Path(tmp)
        project = base / "试用 工程"
        shutil.copytree(kit / "example", project)

        def invoke(verb, src, dst, *rest, error=None):
            p = subprocess.run(
                [exe, "-B", "-X", "utf8", kit / "rabbit.py", verb, src, "--out", dst, *rest],
                capture_output=True,
                cwd=base,
                env=env,
                timeout=180,
            )
            text = (p.stdout + p.stderr).decode("utf8", "replace")
            if error:
                assert p.returncode == 2 and error in text, text
                print("PASS reject", verb, error)
                return
            assert p.returncode == 0, text
            if verb in ("analyze", "optimize", "export"):
                sums(dst, "SHA256SUMS.txt")
                result = data(dst / "report.json")
                assert not result["installed"] and not result["game_tested"]
                assert (dst / "report.html").is_file()
                print("PASS", verb, result["mesh"]["before"], result["mesh"]["after"])
                return result
            print("PASS", verb)

        config = project / "map.toml"
        old = sha(config)
        a = invoke("analyze", config, base / "a", "--triangle-budget", "1000")
        assert a["mesh"]["saved"] == 0 and a["warnings"]
        b = invoke("optimize", project, base / "b")
        assert (
            b["mesh"]["saved"] > 0
            and b["mesh"]["protected_sha256"] == a["mesh"]["protected_sha256"]
        )
        assert (base / "b/model.obj").is_file()
        c = invoke("export", config, base / "c", "--original")
        assert c["mesh"]["before"] == c["mesh"]["after"] and not c["wrote_project"]
        assert c["spawn_slots"] == 16 and c["gates"]["groups"] == 2
        assert not (base / "c/project.bfmap.json").exists()
        assert c["x_wb_checked"] and c["dds_checked"] and c["native_files"] > 20
        assert sum(c["native_size_breakdown"].values()) == c["model_bytes"]
        for rel, checksum in data(base / "c/native-sha256.json").items():
            assert sha(base / "c" / rel) == checksum
        d = invoke("export", config, base / "d", "--project")
        assert d["mesh"]["after"] == b["mesh"]["after"] and d["wrote_project"]
        assert d["model_bytes"] < c["model_bytes"] and (base / "d/project.bfmap.json").is_file()
        assert d["mesh"]["protected_sha256"] == c["mesh"]["protected_sha256"]
        assert sha(config) == old
        invoke("analyze", project, base / "a", error="不会覆盖")
        invoke("optimize", project, base / "x", "--keep-ratio", "0", error="keep_ratio")
        spec = project / "objects.json"
        objects = data(spec)
        objects["art__lantern_red"]["keep_ratio"] = 1
        objects["art__lantern_red"]["name"] = "<script>throw 1</script>"
        spec.write_text(json.dumps(objects, ensure_ascii=False), "utf8")
        result = invoke("optimize", project, base / "e")
        assert 0 < result["mesh"]["saved"] < b["mesh"]["saved"]
        assert "<script>throw 1</script>" not in (base / "e/report.html").read_text("utf8")
        objects["door_red_main_1"]["enabled"] = False
        spec.write_text(json.dumps(objects), "utf8")
        invoke("export", project, base / "x", error="必须有三件可见和一件不可见")
        objects["door_red_main_1"]["enabled"] = True
        objects["art__lantern_red"]["parts"][0]["mesh"] = "../test.npy"
        spec.write_text(json.dumps(objects), "utf8")
        invoke("analyze", project, base / "x", error="相对路径")
        assert not (base / "x").exists()
        if args.blender:
            src = base / "练习 场.blend"
            shutil.copyfile(kit / "Starter.blend", src)
            sig = sha(src)
            opts = ["--blender", args.blender.resolve(strict=True)]
            invoke("scan", src, base / "check", *opts)
            tune = base / "check/tune.toml"
            content = tune.read_text("utf8")
            assert "door_red_main_0" not in content
            tune.write_text(
                content.replace(
                    'name = "art__lantern_red", keep_ratio = 1.0',
                    'name = "art__lantern_red", keep_ratio = 0.7',
                ),
                "utf8",
            )
            invoke("preview", tune, base / "trial", *opts)
            check = data(base / "trial/scan.json")
            assert (
                check["modified"] == 1
                and check["after"] < check["before"]
                and (base / "trial/preview.blend").is_file()
            )
            invoke("extract", src, base / "p", *opts)
            r = invoke("optimize", base / "p", base / "r", "--save-blend", *opts)
            assert r["mesh"]["after"] == b["mesh"]["after"]
            assert sha(src) == sig
            cmd = [
                args.blender.resolve(),
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                base / "r/low.blend",
                "--python-exit-code",
                "7",
                "--python-expr",
                "import bpy;assert all(i.packed_file for i in bpy.data.images if i.type=='IMAGE');assert sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type=='MESH')=="
                + str(r["mesh"]["after"]),
            ]
            subprocess.run(cmd, env=env, check=True, timeout=120, capture_output=True)
            print("PASS Blender copy / packed textures")
    print("Rabbit Kit smoke tests passed")


if __name__ == "__main__":
    main()
