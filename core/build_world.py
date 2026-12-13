"""Bake a project's story once: scene + story skill -> projects/<p>/world.json (+ story_report.md, verify entry).
Usage: python3 -m core.build_world projects/<project>
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from verify.log import record  # noqa: E402


def load_skill(kind, name):
    path = ROOT / "skills" / kind / name / "skill.py"
    spec = importlib.util.spec_from_file_location(f"skills.{kind}.{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(project):
    pdir = ROOT / project
    story = json.loads((pdir / "story.json").read_text())
    scene = json.loads((ROOT / story["scene"]).read_text()) if story.get("scene") else {}
    skill = load_skill("story", story["skill"])
    if story.get("events_override") is not None:
        keep = {e["id"] for e in story["events_override"]}
        scene["events"] = [e for e in scene.get("events", []) if e["id"] not in keep] + story["events_override"]
    baked, rows = skill.compile(story["spec"], scene)
    events = sorted(scene.get("events", []) + baked.get("events", []), key=lambda e: e["f"])
    world = {**scene, **{k: v for k, v in baked.items() if k not in ("events", "end", "scene")}, "events": events,
             "frames": int(baked["end"]) + 1, "title": story.get("title", project), "story_skill": f"{story['skill']}@{skill.VERSION}"}
    out = pdir / "world.json"
    out.write_text(json.dumps(world, ensure_ascii=False))
    lines = [f"# {world['title']}: story report", "", f"- skill {world['story_skill']}, {world['frames']} story frames "
             f"({world['frames'] / world['fps']:.1f} s)", "", "## checks"] + [f"{s} {m}" for s, m in rows]
    lines += ["", "## events"] + [f"- f{e['f']:.0f} ({e['f'] / world['fps']:.2f} s) {e['id']}" +
                                  (f" — {e.get('attack')}→{e.get('defense')} ({e.get('outcome')})" if e.get("kind") == "contact" and e.get("attack") else "")
                                  for e in events]
    (pdir / "story_report.md").write_text("\n".join(lines) + "\n")
    ok = record(f"build_world {project}", inputs=[pdir / "story.json", ROOT / story["scene"], ROOT / "skills/story" / story["skill"] / "skill.py"],
                outputs=[out, pdir / "story_report.md"], checks=rows)
    return world, rows, ok


if __name__ == "__main__":
    world, rows, ok = build(sys.argv[1])
    print((ROOT / sys.argv[1] / "story_report.md").read_text())
    sys.exit(0 if ok else 1)
