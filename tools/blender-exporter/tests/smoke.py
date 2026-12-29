"""Run the public ZIP in a private Blender profile. Does not need a client or a packer."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_sums(folder):
    found = set()
    for row in (folder / "SHA256SUMS.txt").read_text("utf8").splitlines():
        digest, name = row.split("  ", 1)
        assert (folder / name).resolve().is_relative_to(folder)
        assert name not in found and sha(folder / name) == digest, name
        found.add(name)
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert actual == found | {"SHA256SUMS.txt"}
    native = json.loads((folder / "native-sha256.json").read_bytes())
    assert all(sha(folder / p) == value for p, value in native.items())
    return native


def test(blender, archive, work):
    with zipfile.ZipFile(archive) as z:
        assert not z.testzip()
        for name in z.namelist():
            assert name.startswith("RabbitBridge/") and ".." not in name and "\\" not in name
            assert not name.lower().endswith((".pkn", ".exe", ".wb", ".dds", ".pem", ".blend1"))
            if name.endswith(".blend"):
                assert name == "RabbitBridge/Starter.blend"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("BFMB_", "BLENDER_", "PYTHON"))}
    for key in ("RESOURCES", "SCRIPTS", "CONFIG", "DATAFILES", "EXTENSIONS"):
        profile = work / "user" / key.lower()
        profile.mkdir(parents=True)
        env["BLENDER_USER_" + key] = str(profile)
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    base = [str(blender), "--background", "--factory-startup", "--disable-autoexec"]
    run_py = ["--python-exit-code", "7", "--python"]

    def run(argv, failure=False):
        p = subprocess.run(
            list(map(str, argv)), cwd=work, env=env, capture_output=True, timeout=360
        )
        text = (p.stdout + p.stderr).decode("utf8", "replace")
        if p.returncode != (7 if failure else 0) or (failure and "RABBIT_ERROR" not in text):
            print(text[-5000:])
            raise RuntimeError(f"Unexpected Blender exit {p.returncode} (negative test: {failure})")
        return text

    init = run(
        [
            *base,
            *run_py,
            Path(__file__).resolve().with_name("blender_checks.py"),
            "--",
            archive,
            work,
        ]
    )
    assert "ADDON_INSTALL_EXPORT_DISABLE_OK" in init, init[-1000:]
    first = Path((work / "result.txt").read_text("utf8"))
    assert first.is_relative_to(work)
    native = verify_sums(first)
    print("PASS install, enable, copy, export, 45 hashes, assign, spawn, gate, disable", flush=True)
    script = next((work / "user").rglob("RabbitBridge/bridge/publish_mesh.py"))

    def convert(name, target, *extra, fail=False):
        scene = [work / (name + ".blend")] if name else []
        output = work / target
        txt = run(
            [*base, *scene, *run_py, script, "--", "--id", 900, "--out", output, *extra],
            failure=fail,
        )
        if fail:
            assert not output.exists()
        else:
            assert "RABBIT_OK" in txt and (output / "report.json").is_file()
        return txt

    project = first / "project.bfmap.json"
    convert(None, "rebuilt", "--scene", project)
    assert verify_sums(work / "rebuilt") == native
    print("PASS standalone editable-project rebuild matches every native file", flush=True)
    convert("我的练习场", "matched", "--reference", project)
    assert verify_sums(work / "matched") == native
    print("PASS matching project and automatically generated sky", flush=True)
    convert("moved", "changed")
    changed = verify_sums(work / "changed")
    assert changed != native

    def mid(path):
        return next(
            o for o in json.loads(path.read_bytes())["objects"] if o["id"] == "cover__center"
        )

    assert (
        mid(work / "changed/project.bfmap.json")["position"][2] - mid(project)["position"][2] == 7
    )
    print("PASS Blender edit / negative scale / changed output", flush=True)
    convert("new-gate", "gate")
    verify_sums(work / "gate")
    report = json.loads((work / "gate/report.json").read_bytes())
    assert report["gates"]["groups"] == 3 and report["spawns"] == {"red": 1, "blue": 2}
    print("PASS new four-part Y-facing exit and extra spawn", flush=True)
    convert("simple", "plane")
    verify_sums(work / "plane")
    report = json.loads((work / "plane/report.json").read_bytes())
    assert report["gates"]["groups"] == 0 and report["triangle_count"] == 2
    print("PASS two triangles, two spawns and no special markers", flush=True)
    convert("missing-red", "no-red", fail=True)
    convert("broken-gate", "no-cap", fail=True)
    convert("moved", "stale", "--reference", project, fail=True)
    convert("moved", "badpacker", "--packer", project, fail=True)
    run(
        [*base, *run_py, script, "--", "--scene", project, "--out", first, "--id", 900],
        failure=True,
    )
    assert verify_sums(first) == native
    print("PASS missing spawn, broken gate, stale reference, wrong packer, overwrite rejected")
    assert not list(work.rglob(".rb-*"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--blender", type=Path, required=True)
    parser.add_argument("--zip", type=Path, required=True)
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="rabbit-smoke-") as tmp:
        test(opts.blender.resolve(strict=True), opts.zip.resolve(strict=True), Path(tmp).resolve())
    print("PASS ZIP SHA256:", sha(opts.zip))
