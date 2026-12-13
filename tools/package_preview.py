"""Build a TAKE//OVER source ZIP from an explicit runtime and three example projects."""
import argparse
import re
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import studio

TOOLS = """beats.py coverage.py director.py edit.py moves.py studio.py render.py
demo_cctv.py demo_compose.py demo_frames.py demo_grid.py demo_stack.py
frames2mp4.swift mp4info.swift package_preview.py"""
UI = """app.js beam.js ask.js build.js design.js nav.js home.js plan2d.js
home.html index.html build.html design.html flow.css pages3.css steps.css style.css studio.css home.css
vendor/three-LICENSE vendor/OrbitControls.js vendor/three.module.js vendor/three.core.js"""
PROJECT = """world.json world_render.json story.json beats.json coverage.json edit.json
edit_base.json edit_timeline.json edit_report.md story_report.md style.json style_report.md"""


def files():
    for name in ("README.md", "README.zh-CN.md", "LICENSE", "THIRD_PARTY.md", "requirements.txt", ".gitignore", "tests/test_studio.py",
                 "tests/test_roadside.py", "verify/__init__.py", "verify/log.py"):
        yield ROOT / name
    for asset in ("takeover.jpg", "chase.webp", "pass.webp", "retake.webp", "mounts.webp"):
        yield ROOT / "docs" / "readme" / asset
    for folder, names in (("ui", UI), ("tools", TOOLS)):
        for name in names.split():
            yield ROOT / folder / name
    for folder in ("skills", "core", "scenes", "backends/blender"):
        for p in (ROOT / folder).rglob("*"):
            if p.suffix in {".py", ".json"} or p.name in {"SKILL.md", "VERSION", "INDEX.md", "LICENSE", "NOTICE.md"}:
                yield p
    for pid in ("chase", "inn_fight", "street_chase"):
        base = ROOT / "projects" / pid
        for item in PROJECT.split():
            if (base / item).is_file():
                yield base / item
        for shot in studio.project(pid)["shots"]:
            sid = shot["id"]
            yield base / "shots" / (sid + ".json")
            yield base / "out" / sid / "track.json"
            yield base / "out" / sid / "report.json"
            if not shot["thumbnail"]:
                raise ValueError("Missing preview for " + sid)
            yield ROOT / shot["thumbnail"].lstrip("/")


def build(output):
    picks = sorted(set(files()))
    for p in picks:
        rel = p.relative_to(ROOT)
        if not p.is_file() or p.resolve() != p or any(part.startswith(".") and part != ".gitignore" for part in rel.parts):
            raise ValueError(f"Unexpected input: {rel}")
        if p.suffix not in {".png", ".mp4"} and any(prefix in p.read_bytes() for prefix in (b"/" + b"Users/", b"/" + b"var/folders/")):
            raise ValueError(f"Local path found: {rel}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
        for p in picks:
            archive.write(p, "takeover/" + p.relative_to(ROOT).as_posix())
    print(f"{len(picks)} files · {output.stat().st_size / (1024**2):.1f} MiB · {output}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--name", default="takeover-alpha")
    args = cli.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", args.name):
        cli.error("Invalid archive name")
    build(ROOT / ".release" / (args.name + ".zip"))
