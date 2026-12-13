"""Render a project's shots with Blender and build review artefacts.
python3 tools/render.py projects/<p> keys            key frames of every shot (start / event / end) + contact sheet
python3 tools/render.py projects/<p> full S1 S2 ...  every frame of the named shots (+ mp4 per shot)
Options: --res 640x360 --samples 12"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.world import World  # noqa: E402
from verify.log import record  # noqa: E402

from core.runtime import BLENDER  # noqa: E402


def shots_of(pdir):
    stale = set((pdir / "shots/STALE.txt").read_text().split()) if (pdir / "shots/STALE.txt").exists() else set()
    return [p.stem for p in sorted((pdir / "shots").glob("*.json")) if p.stem not in stale]


def run(pdir, mode, names, res=(640, 360), samples=12):
    pdir = ROOT / pdir
    world = World.load(pdir / "world.json")
    wr = pdir / "world_render.json"
    from core.lighting import dress
    rw = dress(world.render_world(), json.loads((pdir / "story.json").read_text()))  # opt-in hero look + light preset (core/lighting.py)
    wr.write_text(json.dumps(rw))
    jobs = []
    for sid in names or shots_of(pdir):
        rep = json.loads((pdir / "out" / sid / "report.json").read_text())
        sub = "keys" if mode == "keys" else "frames"
        jobs.append({"track": str(pdir / "out" / sid / "track.json"), "out": str(pdir / "out" / sid / sub),
                     "frames": rep["key_frames"] if mode == "keys" else None})
    jf = pdir / "out" / f"render_{mode}.json"
    jf.write_text(json.dumps({"world": str(wr), "res": list(res), "samples": samples, "jobs": jobs}))
    t0 = time.time()
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(ROOT / "backends/blender/batch.py"), "--", str(jf)],
                       capture_output=True, text=True)
    dt = time.time() - t0
    if r.returncode:
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit("blender failed")
    outs, want = [], 0
    for j in jobs:
        ts = [f["t"] for f in json.loads(Path(j["track"]).read_text())["frames"]] if j["frames"] is None else sorted(set(j["frames"]))
        want += len(ts)
        outs += [p for p in (Path(j["out"]) / f"{t:06d}.png" for t in ts) if p.exists() and p.stat().st_mtime >= t0]
    rows = [("✓" if len(outs) == want else "✗", f"{len(outs)}/{want} frames rendered in {dt:.0f} s ({res[0]}×{res[1]}, {samples} samples)")]
    if mode == "keys":
        sheet = contact_sheet(pdir, [Path(j["out"]).parent.name for j in jobs])
        outs.append(sheet)
        rows.append(("✓", f"contact sheet {sheet.relative_to(ROOT)}"))
    else:
        for j in jobs:
            d = Path(j["out"])
            mp4 = d.parent / f"{d.parent.name}.mp4"
            fps = json.loads(Path(j["track"]).read_text())["fps"]
            e = subprocess.run(["swift", str(ROOT / "tools/frames2mp4.swift"), str(d), str(mp4), str(fps)], capture_output=True, text=True)
            rows.append(("✓" if e.returncode == 0 and mp4.exists() else "✗", f"{mp4.relative_to(ROOT)} {'' if e.returncode == 0 else e.stderr[-200:]}"))
            outs.append(mp4)
    record(f"render {pdir.name} {mode}", inputs=[wr] + [Path(j["track"]) for j in jobs], outputs=outs[:40], checks=rows)
    for s, m in rows:
        print(s, m)


def contact_sheet(pdir, sids):
    from PIL import Image, ImageDraw, ImageFont
    tw, th, pad, lab = 320, 180, 6, 34
    cols = 3
    img = Image.new("RGB", (cols * (tw + pad) + pad + 260, len(sids) * (th + lab + pad) + pad), (18, 18, 22))
    dr = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/PingFang.ttc", 15)
    except OSError:
        font = ImageFont.load_default()
    for r, sid in enumerate(sids):
        rep = json.loads((pdir / "out" / sid / "report.json").read_text())
        y = pad + r * (th + lab + pad)
        bad = [m for s, m in rep["checks"] if s in ("✗", "⚠")]
        col = (230, 90, 80) if any(s == "✗" for s, _ in rep["checks"]) else (230, 190, 80) if bad else (120, 200, 120)
        dr.text((pad, y + 2), f"{sid}  [{rep['skill']}, {rep['role']}]  {rep['duration']} s  axis {rep['axis_side']}", fill=(235, 235, 235), font=font)
        dr.text((pad, y + 18), (bad[0][:90] if bad else "all checks ✓"), fill=col, font=font)
        for c, t in enumerate(rep["key_frames"]):
            p = pdir / "out" / sid / "keys" / f"{t:06d}.png"
            if p.exists():
                img.paste(Image.open(p).convert("RGB").resize((tw, th)), (pad + c * (tw + pad), y + lab))
        ev = ", ".join(f"{e['id']}@{e['screen_s']}s" for e in rep["events"][:4])
        dr.multiline_text((pad + cols * (tw + pad), y + lab), "\n".join([rep["beat"][:30], ev[:30], ev[30:60]]), fill=(170, 170, 170), font=font)
    out = pdir / "out" / "contact_sheet.png"
    img.save(out)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    opts = {a[i][2:]: a[i + 1] for i in range(len(a)) if a[i].startswith("--")}
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    res = tuple(int(v) for v in opts.get("res", "640x360").split("x"))
    run(pos[0], pos[1], pos[2:], res, int(opts.get("samples", 12)))
