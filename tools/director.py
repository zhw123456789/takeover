"""Director command line: choose edit styles from a menu, apply them to a project's cut, check, preview.

  python3 tools/director.py styles [--json]                       the menu: every edit style, its parameters, an example
  python3 tools/director.py moves [list|search <words>|get <id|name>]  shot techniques by name (pan, dolly zoom, rack focus,
                                                                  iris out, 滑动变焦 ...): how to do each here + a tested example
  python3 tools/director.py style <project> '<json>' [--replace]   validate + add style(s) to style.json, apply, check
  python3 tools/director.py style <project> --reset                no styles: edit.json goes back to the base cut
  python3 tools/director.py apply <project>                       re-expand style.json (after the story or shots changed)
  python3 tools/director.py check <project>                       edit checks + style checks → style_report.md
  python3 tools/director.py preview <project> [--all] [--res 480x270] [--samples 8] [--name tag]
                                                                  low-res key frames of the styled segments → contact sheet
  python3 tools/director.py sample <project> --from <time> --to <time> [--name tag] [--res 480x270]
                                                                  every frame of that stretch, finished (two-up, HUD, transition, grade, letterbox) → mp4

<json> is one style object, a list of them, or {"styles": [...]}, e.g.
  '{"style": "bullet_time", "at": "event:x7_contact", "move": "orbit_descend"}'
Projects without style.json are never touched by any of this."""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import styles as S  # noqa: E402
from verify.log import record  # noqa: E402

from core.runtime import BLENDER  # noqa: E402


def menu(as_json=False):
    out = []
    for n in S.names():
        m = S.module(n)
        out.append({"style": n, "summary": m.SUMMARY, "example": m.EXAMPLE, "params": m.PARAMS})
    if as_json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    print("EDIT STYLES — add with: python3 tools/director.py style <project> '<json>'   (details: skills/edit/<style>/SKILL.md)\n")
    for d in out:
        print(f"{d['style']}: {d['summary']}")
        for k, p in d["params"].items():
            req = "required" if p.get("required") else f"default {json.dumps(p.get('default'))}"
            rng = f", {p['min']}–{p['max']}" if "min" in p else ""
            ch = f", one of {'|'.join(p['choices'])}" if "choices" in p else ""
            print(f"    {k:<12} {p['type']}{rng}{ch} ({req}): {p['help']}")
        print(f"    example: {json.dumps(d['example'], ensure_ascii=False)}\n")
    print("Times: a story frame number or \"event:<id>\", \"event:<id>+12\" (frames), \"event:<id>-0.5s\" (seconds).")
    print("Order matters: styles apply top to bottom, each on the result of the ones before. cut_on_action always goes first;")
    print("grammar styles first, effects next, speed_ramp / dutch / letterbox / transition / grade last (they finish whatever shots end up there).")


def parse(text):
    try:
        d = json.loads(text)
    except json.JSONDecodeError as e:
        raise S.StyleError(f"that is not valid JSON ({e.msg} at character {e.pos}); use double quotes, e.g. "
                           "'{\"style\": \"speed_ramp\", \"at\": \"event:x5_contact\"}'")
    if isinstance(d, dict) and "styles" in d:
        d = d["styles"]
    return d if isinstance(d, list) else [d]


def show(rows):
    for s, m in rows:
        print(s, m)
    n = {k: sum(1 for s, _ in rows if s == k) for k in "✗⚠"}
    print(f"\n{n['✗']} ✗, {n['⚠']} ⚠")
    return n


def do_apply(pdir, reqs):
    C, reqs, rows = S.apply(pdir, reqs)
    rows += [("ℹ", m) for m in C.notes]
    return rows


def do_check(pdir):
    rows, timeline = S.check(pdir)
    ed = json.loads((pdir / "edit.json").read_text())
    md = [f"# styles: {pdir.name}", "", "styles: " + (", ".join(r["style"] for r in ed.get("styles", [])) or "none"), "", "## checks"]
    md += [f"{s} {m}" for s, m in rows] + ["", "## timeline"]
    md += [f"- {s['start_s']:6.2f} s  {s['screen_s']:4.2f} s  {s['shot']:<32} {s.get('style', ''):<15} {s.get('why', '')}" for s in timeline]
    (pdir / "style_report.md").write_text("\n".join(md) + "\n")
    record(f"director check {pdir.name}", inputs=[pdir / "edit.json"] + ([pdir / "style.json"] if (pdir / "style.json").exists() else []),
           outputs=[pdir / "style_report.md"], checks=rows)
    return rows, timeline


def cmd_style(pdir, args):
    sf = pdir / "style.json"
    if "--reset" in args:
        sf.write_text(json.dumps({"styles": []}, indent=1))
        bf = pdir / "edit_base.json"
        if bf.exists():
            (pdir / "edit.json").write_text(bf.read_text())
        print("no styles; edit.json is the base cut again")
        return 0
    text = next((a for a in args if not a.startswith("--")), None)
    if text is None:
        raise S.StyleError("give the style as JSON, e.g. '{\"style\": \"bullet_time\", \"at\": \"event:x7_contact\"}'; "
                           "list them with: python3 tools/director.py styles")
    new = [S.validate(pdir, r) for r in parse(text)]
    old = [] if "--replace" in args else S.load_styles(pdir)
    reqs = old + new
    if sum(1 for r in reqs if r["style"] == "cut_on_action") > 1:
        raise S.StyleError("cut_on_action appears twice; keep one (it sets the pace of the whole base cut) or use --replace")
    rows = do_apply(pdir, reqs)  # raises before style.json is written if a style cannot be built
    sf.write_text(json.dumps({"styles": reqs}, ensure_ascii=False, indent=1))
    record(f"director style {pdir.name}", inputs=[], outputs=[sf, pdir / "edit.json"], checks=rows, note=text[:300])
    crow, _ = do_check(pdir)
    n = show(rows + crow)
    print(f"style.json now: {[r['style'] for r in reqs]}; report {pdir.relative_to(ROOT) / 'style_report.md'}")
    return 1 if n["✗"] else 0


# ---- preview ---------------------------------------------------------------------------------------------------------
def pick(seg, frames, n):
    ts = [f for f in frames if seg["in"] <= f["w"] < seg["out"]]
    if not ts:
        return []
    if n == "edges":
        return [ts[-1]] if seg.get("_edge") == "out" else [ts[0]]
    k = len(ts)
    idx = sorted({min(k - 1, round((k - 1) * (j + 0.5) / n)) for j in range(n)}) if n > 1 else [k // 2]
    return [ts[i] for i in idx]


def plan(pdir, timeline, all_segs):
    rows = []
    for i, s in enumerate(timeline):
        st = s.get("style")
        near = any(timeline[j].get("style") for j in (i - 1, i + 1) if 0 <= j < len(timeline))
        if not (all_segs or st or near or s.get("transitions") or s.get("grade")):
            continue
        tr = json.loads((pdir / "out" / s["shot"] / "track.json").read_text())["frames"]
        ts = [f for f in tr if s["in"] <= f["w"] < s["out"]]
        if st == "bullet_time" and s["shot"].startswith("S"):
            fr = pick(s, tr, 5)
        elif st == "oner":
            fr = pick(s, tr, 5)
        elif st == "event_sync_cut":
            nxt = timeline[i + 1] if i + 1 < len(timeline) else None
            fr = ([ts[0]] if i and timeline[i - 1].get("style") == "event_sync_cut" else []) + pick(s, tr, 1)
            if nxt and nxt.get("style") == "event_sync_cut":
                fr = pick(s, tr, 1) + [ts[-1]]
        elif st == "split" and ts:  # show the slide in / out
            idx = sorted({0, min(2, len(ts) - 1), len(ts) // 2, max(0, len(ts) - 3), len(ts) - 1})
            fr = [ts[j] for j in idx]
        elif st in ("speed_ramp", "whip_transition", "match_cut", "pov_cut", "linger"):
            fr = pick(s, tr, 3)
        elif ts and st in ("smash_cut", "reaction_insert", "cross_cut"):
            fr = [ts[0], ts[-1]] if len(ts) > 1 else ts
        else:
            fr = pick(s, tr, 1)
        if s.get("transitions"):  # transition: first, middle and last frame of each half that sits on this segment
            want = {r[0] for t in s["transitions"] for r in (t["frames"][0], t["frames"][len(t["frames"]) // 2], t["frames"][-1])}
            fr = sorted({f["t"]: f for f in fr + [f for f in ts if f["t"] in want]}.values(), key=lambda f: f["t"])
        rows.append((i, s, fr))
    return rows


def blender(pdir, jobs, res, samples, keys):
    """Render {shot: {screen frame t}} into keys/<shot>/NNNNNN.png in one Blender process (≤ 2 Blenders on the machine)."""
    from tools.demo_frames import world_render
    wr = world_render(pdir)
    J = pdir / "out" / "styles" / "render_preview.json"
    J.parent.mkdir(parents=True, exist_ok=True)
    J.write_text(json.dumps({"world": str(wr), "res": list(res), "samples": samples,
                             "jobs": [{"track": str(pdir / "out" / sid / "track.json"), "out": str(keys / sid), "frames": sorted(ts)}
                                      for sid, ts in jobs.items()]}))
    for k in range(120):  # at most 2 Blender processes on this machine
        n = len(subprocess.run(["pgrep", "-x", "Blender"], capture_output=True, text=True).stdout.split())
        if n < 2:
            break
        if k == 0:
            print(f"{n} Blender processes running; waiting for a free slot")
        time.sleep(15)
    else:
        raise SystemExit("two Blender processes stayed busy for 30 min; try again later")
    t0 = time.time()
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(ROOT / "backends/blender/batch.py"), "--", str(J)],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:])
        raise SystemExit("blender failed")
    return J, time.time() - t0


def transition_at(s, f):
    """(transition entry, its row) if screen frame f of segment s is inside a transition (skills/edit/transition), else None."""
    for t in s.get("transitions") or []:
        for r in t["frames"]:
            if r[0] == f["t"]:
                return t, r
    return None


def panels(s, f):
    """(shot, track frame) pairs the finished frame f of segment s is built from: its shot, the second split panel, the other
    side of a dissolve / wipe."""
    out = [(sid, f["t"]) for sid in (s["split"]["shots"] if s.get("split") else [s["shot"]])]
    hit = transition_at(s, f)
    if hit and hit[0].get("other") and hit[1][1] is not None:
        out.append((hit[0]["other"], hit[1][1]))
    return out


def frame_image(pdir, s, f, keys, fps, k=None, n=None, size=(640, 360)):
    """The finished screen frame for track frame f of segment s: split panels, CCTV look + HUD, transition, grade, letterbox.
    None if missing. Grade (skills/edit/grade) works on the finished picture, after the transition, so a dissolve is graded
    as one picture; letterbox comes last, so the bars stay pure black."""
    from PIL import Image
    p = keys / s["shot"] / f"{f['t']:06d}.png"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB").resize(size)
    if s.get("split"):
        pb = keys / s["split"]["shots"][1] / f"{f['t']:06d}.png"
        if not pb.exists():
            return None
        im = S.module("split").compose(im, Image.open(pb).convert("RGB"), s["split"], size, k, n)
    if s.get("style") == "cctv_jump" and s.get("hud"):
        from tools.demo_cctv import cctv_look, hud
        h = s["hud"]
        cfg = {"labels": {s["shot"]: h["label"]}, "clock_start_s": h["clock_start_s"], "date": h["date"]}
        im = hud(cctv_look(im, int(f["w"]), size), cfg, s["shot"], f["w"], fps, 0)
    hit = transition_at(s, f) if s.get("transitions") else None
    if hit:  # fade / dissolve / wipe / iris (skills/edit/transition); the other shot is on the same story frame
        t, r = hit
        other = None
        if t.get("other") and r[1] is not None:
            po = keys / t["other"] / f"{r[1]:06d}.png"
            if not po.exists():
                return None
            other = Image.open(po).convert("RGB").resize(size)
        im = S.module("transition").compose(im, other, t, r, size)
    if s.get("grade"):  # colour look, grain, vignette, aberration, light leak, fisheye, tilt-shift (only frames inside its range)
        im = S.module("grade").compose(im, s["grade"], f, fps)
    if s.get("letterbox"):
        from PIL import ImageDraw
        bar = round((size[1] - size[0] / s["letterbox"]) / 2)
        if bar > 0:
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, size[0], bar], fill=(0, 0, 0))
            d.rectangle([0, size[1] - bar, size[0], size[1]], fill=(0, 0, 0))
    return im


def _opts(args):
    return {args[i][2:]: args[i + 1] for i in range(len(args) - 1) if args[i].startswith("--") and not args[i + 1].startswith("--")}


def cmd_preview(pdir, args):
    from PIL import Image, ImageDraw
    opts = _opts(args)
    res = tuple(int(v) for v in opts.get("res", "480x270").split("x"))
    samples = int(opts.get("samples", 8))
    rows_c, timeline = do_check(pdir)
    ed = json.loads((pdir / "edit.json").read_text())
    fps = json.loads((pdir / "world.json").read_text())["fps"]
    tag = opts.get("name") or ("+".join(r["style"] for r in ed.get("styles", [])) or "base")
    P = plan(pdir, timeline, "--all" in args)
    keys = pdir / "out" / "styles" / "keys"
    jobs = {}
    for _, s, fr in P:
        for f in fr:  # split: both panels on the same screen frames; transition: the other shot on the same story frame
            for sid, t in panels(s, f):
                jobs.setdefault(sid, set()).add(t)
    n_frames = sum(len(v) for v in jobs.values())
    J, dt = blender(pdir, jobs, res, samples, keys)
    # ---- contact sheet: one row per segment ----
    from tools.demo_compose import font
    tw, th, pad, lab = 320, 180, 6, 22
    cols = max(len(fr) for _, _, fr in P) if P else 1
    sheet = Image.new("RGB", (pad + 330 + cols * (tw + pad), pad + len(P) * (th + pad) + 40), (18, 18, 22))
    d = ImageDraw.Draw(sheet)
    f1, f2 = font(15), font(13)
    styles_txt = ", ".join(r["style"] for r in ed.get("styles", [])) or "no styles"
    d.text((pad, 10), f"{pdir.name} · {styles_txt} · {len(timeline)} segments, {sum(s['screen_s'] for s in timeline):.1f} s", fill=(235, 235, 235), font=f1)
    colours = {"bullet_time": (255, 216, 74), "oner": (120, 200, 255), "cctv_jump": (140, 230, 140), "event_sync_cut": (255, 140, 120),
               "speed_ramp": (210, 150, 255), "cut_on_action": (230, 230, 230), "split": (120, 230, 230)}
    missing = 0
    for r_, (i, s, fr) in enumerate(P):
        y = 40 + pad + r_ * (th + pad)
        st = s.get("style") or ""
        d.text((pad, y), f"#{i + 1}  {s['start_s']:.2f} s  ({s['screen_s']:.2f} s)", fill=(235, 235, 235), font=f1)
        d.text((pad, y + lab), s["shot"][:38], fill=(200, 200, 200), font=f2)
        d.text((pad, y + 2 * lab), st or "(base cut)", fill=colours.get(st, (255, 190, 120) if st else (150, 150, 150)), font=f1)
        why = s.get("why", "")
        for k in range(3):
            d.text((pad, y + 3 * lab + k * 18), why[k * 40:(k + 1) * 40], fill=(160, 160, 160), font=f2)
        allts = [x["t"] for x in json.loads((pdir / "out" / s["shot"] / "track.json").read_text())["frames"] if s["in"] <= x["w"] < s["out"]]
        for c, f in enumerate(fr):
            im = frame_image(pdir, s, f, keys, fps, allts.index(f["t"]) if f["t"] in allts else None, len(allts))
            if im is None:
                missing += 1
                continue
            k = min(tw / im.width, th / im.height)
            im = im.resize((round(im.width * k), round(im.height * k)))
            x = pad + 330 + c * (tw + pad)
            sheet.paste(im, (x + (tw - im.width) // 2, y + (th - im.height) // 2))
            d.text((x + 6, y + th - 20), f"story f{f['w']:.1f}", fill=(255, 255, 255), font=f2, stroke_width=2, stroke_fill=(0, 0, 0))
    out = pdir / "out" / "styles" / f"contact_{tag}.png"
    sheet.save(out)
    rows = [("✓" if not missing else "✗", f"{n_frames - missing}/{n_frames} preview frames rendered in {dt:.0f} s ({res[0]}×{res[1]}, {samples} samples)"),
            ("✓", f"contact sheet {out.relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out}")]
    record(f"director preview {pdir.name} {tag}", inputs=[pdir / "edit.json", J], outputs=[out], checks=rows)
    for s, m in rows:
        print(s, m)
    return 0 if not missing else 1


def cmd_sample(pdir, args, *, output=None):
    """Every screen frame of the cut between --from and --to (story frames or event refs), finished (split, HUD,
    transition, grade, letterbox), low-res → out/styles/sample_<name>/ + .mp4 + a filmstrip png."""
    from PIL import Image, ImageDraw
    from core.world import World
    from tools.demo_cctv import fresh
    opts = _opts(args)
    res = tuple(int(v) for v in opts.get("res", "480x270").split("x"))
    W = World.load(pdir / "world.json")
    a = W.t(opts["from"]) if "from" in opts else 0.0
    b = W.t(opts["to"]) if "to" in opts else W.d["frames"] - 1.0
    _, timeline = do_check(pdir)
    keys = pdir / "out" / "styles" / "keys"
    plan_, jobs = [], {}
    for s in timeline:
        if s["out"] <= a or s["in"] >= b:
            continue
        tr = json.loads((pdir / "out" / s["shot"] / "track.json").read_text())["frames"]
        allf = [f for f in tr if s["in"] <= f["w"] < s["out"]]
        for k, f in enumerate(allf):
            if a <= f["w"] < b:
                plan_.append((s, f, k, len(allf)))
                for sid, t in panels(s, f):
                    jobs.setdefault(sid, set()).add(t)
    J, dt = blender(pdir, jobs, res, int(opts.get("samples", 8)), keys)
    name = opts.get("name", "sample")
    od = fresh(pdir / "out" / "styles" / f"sample_{name}")
    frames = []
    for i, (s, f, k, n) in enumerate(plan_):
        im = frame_image(pdir, s, f, keys, W.fps, k, n, size=res)  # --res is the finished film's size too
        if im is None:
            continue
        im.save(od / f"{i:06d}.png")
        frames.append((im, s, f))
    if not frames or len(frames) != len(plan_):
        raise ValueError(f"incomplete sample: {len(frames)}/{len(plan_)} frames")
    mp4 = output or od.parent / f"{od.name}.mp4"
    mp4.parent.mkdir(parents=True, exist_ok=True)
    e = subprocess.run(["swift", str(ROOT / "tools/frames2mp4.swift"), str(od), str(mp4), str(W.fps)], capture_output=True, text=True)
    step = max(1, len(frames) // 24)
    strip = frames[::step]
    cols, tw, th = 6, 320, 180
    sheet = Image.new("RGB", (cols * (tw + 4) + 4, ((len(strip) + cols - 1) // cols) * (th + 4) + 4), (18, 18, 22))
    d = ImageDraw.Draw(sheet)
    for j, (im, s, f) in enumerate(strip):
        x, y = 4 + (j % cols) * (tw + 4), 4 + (j // cols) * (th + 4)
        sheet.paste(im.resize((tw, th)), (x, y))
        tr = transition_at(s, f)
        lab = (tr[0]["kind"].upper() + " " if tr else "2-UP " if s.get("split") else "1-UP ") + f"f{f['w']:.1f}"
        d.text((x + 6, y + th - 18), lab, fill=(255, 255, 0) if s.get("split") else (255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
    png = od.parent / f"{od.name}_strip.png"
    sheet.save(png)
    two = sum(1 for _, s, _ in frames if s.get("split"))
    rows = [("✓" if len(frames) == len(plan_) else "✗", f"{len(frames)}/{len(plan_)} frames ({two} two-up, {len(frames) - two} single) rendered in {dt:.0f} s"),
            ("✓" if e.returncode == 0 and mp4.exists() else "✗", f"{mp4.relative_to(ROOT)} ({len(frames) / W.fps:.1f} s) {e.stderr[-200:] if e.returncode else ''}"),
            ("✓", f"filmstrip {png.relative_to(ROOT)}")]
    record(f"director sample {pdir.name} {name}", inputs=[pdir / "edit.json"], outputs=[mp4, png], checks=rows)
    for s, m in rows:
        print(s, m)
    return 0 if all(s == "✓" for s, _ in rows) else 1


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "styles":
        menu("--json" in argv)
        return 0
    if cmd == "moves":  # the shot-technique catalog (tools/moves.py): camera moves, angles, transitions, looks by name
        from tools import moves
        moves.main(argv[1:] or ["list"])
        return 0
    if len(argv) < 2:
        print(f"'{cmd}' needs a project, e.g. python3 tools/director.py {cmd} projects/inn_fight")
        return 2
    pdir = (ROOT / argv[1]).resolve() if not Path(argv[1]).is_absolute() else Path(argv[1])
    if not (pdir / "world.json").exists():
        print(f"✗ {argv[1]} is not a built project (no world.json); build it first: python3 -m core.build_world {argv[1]}")
        return 2
    try:
        if cmd == "style":
            return cmd_style(pdir, argv[2:])
        if cmd == "apply":
            rows = do_apply(pdir, None)
            record(f"director apply {pdir.name}", inputs=[pdir / "style.json"], outputs=[pdir / "edit.json"], checks=rows)
            crow, _ = do_check(pdir)
            return 1 if show(rows + crow)["✗"] else 0
        if cmd == "check":
            rows, _ = do_check(pdir)
            return 1 if show(rows)["✗"] else 0
        if cmd == "preview":
            return cmd_preview(pdir, argv[2:])
        if cmd == "sample":
            return cmd_sample(pdir, argv[2:])
    except ValueError as e:  # StyleError and style build problems: one plain sentence
        print(f"✗ {e}")
        return 2
    print(f"unknown command {cmd!r}; commands: styles, style, apply, check, preview, sample")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
