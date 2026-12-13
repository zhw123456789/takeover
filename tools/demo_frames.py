"""Render chosen story moments of several shots of one project with its hero look (quick look tests / stills).
python3 tools/demo_frames.py projects/<p> <out_dir> <res WxH> <samples> SHOT:story_frame [SHOT:story_frame ...]
Each SHOT:w renders the screen frame whose story time is nearest w (so the same instant across cameras); SHOT:all every
frame; SHOT:a..b screen frames a..b (to split one shot over parallel Blender processes); append @EV for a per-shot exposure
shift (SHOT:all@2.5)."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.world import World  # noqa: E402

from core.runtime import BLENDER  # noqa: E402


def world_render(P):
    from core.lighting import dress
    rw = dress(World.load(P / "world.json").render_world(), json.loads((P / "story.json").read_text()))  # look + light preset
    (P / "world_render.json").write_text(json.dumps(rw))
    return P / "world_render.json"


def nearest(P, sid, w):
    F = json.loads((P / "out" / sid / "track.json").read_text())["frames"]
    return min(F, key=lambda f: abs(f["w"] - w))["t"]


def render(P, out, res, samples, picks, every=False):
    """picks: [(shot, story_w | None)]; None = every frame of the shot. Returns seconds taken."""
    def frames(s, w):
        if w is None:
            return None
        if isinstance(w, tuple):
            return list(range(w[0], w[1] + 1))
        return [nearest(P, s, w)]
    jobs = [{"track": str(P / "out" / s / "track.json"), "out": str(Path(out) / s), "frames": frames(s, w), "ev": ev} for s, w, *e in picks
            for ev in [e[0] if e else 0.0]]
    J = P / "out" / f"demo_frames_{os.getpid()}.json"  # one job file per process: parallel renders don't clash
    J.write_text(json.dumps({"world": str(world_render(P)), "res": list(res), "samples": samples, "jobs": jobs}))
    t = time.time()
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(ROOT / "backends/blender/batch.py"), "--", str(J)],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:])
        raise SystemExit("blender failed")
    return time.time() - t


if __name__ == "__main__":
    P, out, res, smp = Path(sys.argv[1]), sys.argv[2], tuple(int(v) for v in sys.argv[3].split("x")), int(sys.argv[4])
    def spec(v):
        if v == "all":
            return None
        if ".." in v:
            return tuple(int(x) for x in v.split(".."))
        return float(v)
    picks = []
    for a in sys.argv[5:]:
        s, v = a.split(":", 1)
        v, ev = (v.split("@") + ["0"])[:2]
        picks.append((s, spec(v), float(ev)))
    print(f"{render(P, out, res, smp, picks):.0f} s")
