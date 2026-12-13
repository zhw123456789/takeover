"""N-camera grid demo with a shared freeze (demo_freeze): many cameras rolling on ONE world, all frozen on the same story
frame, then one camera swings round the frozen moment (bullet time). No ffmpeg: PIL frames -> tools/frames2mp4.swift.

  python3 tools/demo_grid.py projects/<p> plan               -> out/grid_plan.json: which frames to render (lo = grid cells, hi = cut)
  python3 tools/demo_grid.py projects/<p> render lo|hi <dir> -> one Blender process renders those frames (dir/<shot>/NNNNNN.png)
  python3 tools/demo_grid.py projects/<p> compose <lo> <hi> <out_dir>   split.mp4, cut.mp4, stills, handoff refs, numbers.json

Frames of a story-clock camera that share a story time (the freeze) are identical, so only the first one is rendered and
reused (`canon`). Setup in projects/<p>/compose.json (grid order, labels, the bullet-time shot and the shot it starts on).
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.demo_compose import font, gizmo, label, letterbox, realtime, rgb, to_mp4  # noqa: E402

from core.runtime import BLENDER  # noqa: E402
W_, H_ = 1920, 1080


def fresh(d):
    """A new, empty frame folder next to d (d_2, d_3, ...): earlier frames are never deleted, a re-run just uses a new folder."""
    d, k = Path(d), 1
    while True:
        c = d if k == 1 else d.with_name(f"{d.name}_{k}")
        if not c.exists():
            c.mkdir(parents=True)
            return c
        k += 1


def tracks(P, shots):
    return {s: json.loads((P / "out" / s / "track.json").read_text())["frames"] for s in shots}


def canon(T):
    """screen frame -> the first screen frame showing the same story time with the same camera (freeze frames repeat)."""
    out, seen = {}, {}
    for f in T:
        k = (round(f["w"], 3), tuple(f["cam"]), tuple(f["look"]), f["focal"])
        out[f["t"]] = seen.setdefault(k, f["t"])
    return out


def cfg_of(P):
    return json.loads((P / "compose.json").read_text())


def hit_frame(P, cfg):
    W = json.loads((P / "world.json").read_text())
    return next(e["f"] for e in W["events"] if e["id"] == cfg["freeze_event"])


def cut_rows(cfg, T, fps, hit):
    """[(shot, [track frames])] for the cut. Segments: [shot, from_s, to_s, bang]; from/to may be "hit" (the frozen frame,
    exclusive end = up to the freeze) or "hit+" (after it). A shot listed with "all" plays its whole track."""
    rows = []
    for shot, s0, s1, *bang in cfg["cut"]:
        F = T[shot]
        if s0 == "all":
            sel = F
        else:
            lo = hit if s0 == "hit+" else s0 * fps
            hi = hit if s1 == "hit" else s1 * fps
            sel = [f for f in F if (f["w"] > lo if s0 == "hit+" else f["w"] >= lo) and f["w"] < hi]
        rows.append((shot, sel, bang[0] if bang else ""))
    return rows


def plan(P):
    cfg = cfg_of(P)
    shots = cfg["grid"] + [cfg["bt"]]
    T = tracks(P, shots)
    fps = json.loads((P / "world.json").read_text())["fps"]
    lo = {s: sorted(set(canon(T[s]).values())) for s in cfg["grid"]}
    hi = {}
    for shot, sel, _ in cut_rows(cfg, T, fps, hit_frame(P, cfg)):
        c = canon(T[shot])
        hi.setdefault(shot, set()).update(c[f["t"]] for f in sel)
    hi[cfg["bt"]] = set(canon(T[cfg["bt"]]).values())
    hi[cfg["bt_from"]] = hi.get(cfg["bt_from"], set()) | {next(f["t"] for f in T[cfg["bt_from"]] if f["w"] >= hit_frame(P, cfg))}
    out = {"lo": lo, "hi": {k: sorted(v) for k, v in hi.items()}}
    (P / "out" / "grid_plan.json").write_text(json.dumps(out))
    n_lo, n_hi = sum(map(len, lo.values())), sum(map(len, out["hi"].values()))
    print(f"lo: {n_lo} frames over {len(lo)} cameras; hi: {n_hi} frames over {len(out['hi'])} shots")
    return out


def render(P, which, outdir, res, samples):
    """One Blender process for every planned frame of `which` (lo | hi)."""
    from tools.demo_frames import world_render
    pl = json.loads((P / "out" / "grid_plan.json").read_text())[which]
    cfg = cfg_of(P)  # optional per-shot exposure (compose.json "ev") and camera-only hiding (shot "see_through": a roofless overhead)
    see = {s: json.loads((P / "shots" / f"{s}.json").read_text()).get("see_through") for s in pl}
    jobs = [{"track": str(P / "out" / s / "track.json"), "out": str(Path(outdir) / s), "frames": ts, "ev": cfg.get("ev", {}).get(s, 0.0),
             **({"hide_camera": see[s]} if see.get(s) else {}),
             **({"fog_scale": cfg["fog_scale"][s]} if s in cfg.get("fog_scale", {}) else {})} for s, ts in pl.items()]  # optional per-shot fog
    J = P / "out" / f"grid_render_{which}.json"
    J.write_text(json.dumps({"world": str(world_render(P)), "res": list(res), "samples": samples, "jobs": jobs}))
    t = time.time()
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(ROOT / "backends/blender/batch.py"), "--", str(J)],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:])
        raise SystemExit("blender failed")
    dt = time.time() - t
    n = sum(map(len, pl.values()))
    print(f"{which}: {n} frames at {res[0]}×{res[1]}, {samples} samples in {dt:.0f} s ({dt / max(n, 1):.2f} s/frame)")
    return n, dt


class Frames:
    def __init__(self, root, T):
        self.root, self.T, self.c = Path(root), T, {s: canon(F) for s, F in T.items()}
        self._cache = {}

    def get(self, shot, t, size=None):
        k = (shot, self.c[shot][t], size)
        if k not in self._cache:
            im = Image.open(self.root / shot / f"{self.c[shot][t]:06d}.png").convert("RGB")
            self._cache[k] = im.resize(size, Image.LANCZOS) if size and size != im.size else im
            if len(self._cache) > 400:
                self._cache.pop(next(iter(self._cache)))
        return self._cache[k]


def grid_img(cfg, T, lo, i, frozen=False, hl=None, overlay=True):
    """3×3 (or cols×rows) grid at screen frame index i of every grid track."""
    cols = cfg.get("cols", 3)
    n = len(cfg["grid"])
    rows = (n + cols - 1) // cols
    cw, ch = W_ // cols, H_ // rows
    img = Image.new("RGB", (W_, H_), (0, 0, 0))
    fps = 24
    for k, s in enumerate(cfg["grid"]):
        x, y = (k % cols) * cw, (k // cols) * ch
        fr = T[s][min(i, len(T[s]) - 1)]
        cell = lo.get(s, fr["t"], (cw, ch)).copy()
        if s == cfg.get("overview"):
            cell = overview_cell(cell, fr, cfg, T, i, (cw, ch))
        img.paste(cell, (x, y))
        if overlay:
            d = ImageDraw.Draw(img)
            col = rgb(cfg["colours"].get(s, "#f0f0f0"))
            label(d, (x + 12, y + 10), f"{k + 1}  {cfg['labels'][s]}", 17, col)
            d.text((x + cw - 12, y + ch - 10), f"f{fr['w']:06.2f}", fill=(255, 255, 255), font=font(18, mono=True), anchor="rd",
                   stroke_width=2, stroke_fill=(0, 0, 0))
        if frozen or hl == k:
            d = ImageDraw.Draw(img)
            d.rectangle([x + 2, y + 2, x + cw - 3, y + ch - 3], outline=(255, 216, 74) if hl == k else (240, 240, 240), width=4 if hl == k else 2)
    d = ImageDraw.Draw(img)
    for c in range(1, cols):
        d.line([(c * cw, 0), (c * cw, H_)], fill=(0, 0, 0), width=4)
    for r in range(1, rows):
        d.line([(0, r * ch), (W_, r * ch)], fill=(0, 0, 0), width=4)
    return img


def overview_cell(cell, fr_view, cfg, T, i, size):
    """Draw every other rolling camera (numbered body + frustum) into the overhead cell."""
    over = Image.new("RGBA", size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    tops = []
    marks = []
    for pth in cfg.get("_paths", []):  # opt-in compose.json "paths": a vehicle's whole 3D line (flown so far bright, still to fly dim)
        marks.append(draw_path(od, fr_view, size, pth))
    for k, s in enumerate(cfg["grid"]):
        if s == cfg["overview"]:
            continue
        fr = T[s][min(i, len(T[s]) - 1)]
        body, sides, apex = gizmo(fr_view, size, fr, cfg.get("frustum_m", 1.3), body=cfg.get("gizmo_body", 0.45), aspect=size[0] / size[1])
        c = rgb(cfg["colours"].get(s, "#f0f0f0"))
        for tri in sides:
            od.polygon(tri, fill=(*c, 38))
            od.line([tri[0], tri[1]], fill=(*c, 200), width=1)
        if body:
            od.polygon(body, fill=(*[int(v * 0.5) for v in c], 255), outline=(*c, 255))
        if apex:
            tops.append((k + 1, c, apex))
    img = Image.alpha_composite(cell.convert("RGBA"), over)
    d = ImageDraw.Draw(img)
    for n, c, (x, y) in tops:
        d.text((x + 6, y - 20), str(n), fill=(*c, 255), font=font(17), stroke_width=3, stroke_fill=(0, 0, 0))
    for m in marks:
        if m:
            (x, y), c, tag = m
            d.ellipse([x - 9, y - 9, x + 9, y + 9], outline=(*c, 255), width=2)
            if tag:
                d.text((x + 12, y + 4), tag, fill=(*c, 255), font=font(15), stroke_width=3, stroke_fill=(0, 0, 0))
    return img.convert("RGB")


def load_paths(P, cfg):
    """compose.json "paths": [{"vehicle": id, "colour": "#..", "tag": "FPV"}] -> 3D points per story frame (a 3D-flown
    vehicle's baked height, else 0.4 m above the road) for draw_path."""
    W = json.loads((P / "world.json").read_text())
    out = []
    for p in cfg.get("paths", []):
        V = W["vehicles"][p["vehicle"]]
        ys = [r[0] for r in V["fly"]] if V.get("fly") else [0.4] * len(V["track"])
        out.append({"pts": [(r[0], y, r[1]) for r, y in zip(V["track"], ys)], "colour": rgb(p.get("colour", "#f0f0f0")), "tag": p.get("tag", ""),
                    "ground": p.get("ground", True), "width": p.get("width", 3)})
    return out


def draw_path(od, view, size, pth):
    """The path through `view` (no lens roll: the overview camera): flown part bright, the rest dim, a faint shadow on
    the ground with a tick every 0.5 s (reads the height); returns (current position px, colour, tag) for a marker."""
    from tools.demo_compose import project, px
    w = view["w"]
    pts, c = pth["pts"], pth["colour"]
    asp = size[0] / size[1]
    P = lambda q: (lambda s: px(s, size) if s else None)(project(view, q, asp, clip=False))  # noqa: E731
    sc = [P(q) for q in pts]
    if pth["ground"]:
        gs = [P((q[0], 0.02, q[2])) for q in pts]
        for k in range(len(pts) - 1):
            if gs[k] and gs[k + 1]:
                od.line([gs[k], gs[k + 1]], fill=(*c, 55), width=1)
        for k in range(0, len(pts), 12):
            if gs[k] and sc[k] and pts[k][1] > 0.6:
                od.line([gs[k], sc[k]], fill=(*c, 70), width=1)
    for k in range(len(pts) - 1):
        if sc[k] and sc[k + 1]:
            past = k + 1 <= w
            od.line([sc[k], sc[k + 1]], fill=(*c, 235) if past else (*c, 90), width=pth["width"] if past else max(1, pth["width"] - 1))
    k = min(int(round(w)), len(pts) - 1)
    return (sc[k], c, pth["tag"]) if sc[k] else None


STYLE = {}  # compose.json "banner": {"soft": true, "alpha": 150, "size": 20, "freeze_y": 0.333}; empty = the v1 look


def banner(d, text, y, size=30, col=(255, 216, 74)):
    if not STYLE.get("soft"):
        label(d, (W_ // 2, y), text, size, col, anchor="mm")
        return
    size = min(size, STYLE.get("size", 20))  # smaller, on a see-through strip, so it never hides a cell's figures
    da = ImageDraw.Draw(d._image, "RGBA")
    f = font(size)
    l, t, r, b = da.textbbox((W_ // 2, y), text, font=f, anchor="mm")
    da.rectangle([l - 12, t - 6, r + 12, b + 6], fill=(0, 0, 0, STYLE.get("alpha", 150)))
    da.text((W_ // 2, y), text, fill=(*col, 235), font=f, anchor="mm")


def compose(P, lo_dir, hi_dir, O):
    cfg = cfg_of(P)
    STYLE.clear()
    STYLE.update(cfg.get("banner", {}))
    if cfg.get("paths"):
        cfg["_paths"] = load_paths(P, cfg)
    W = json.loads((P / "world.json").read_text())
    fps = W["fps"]
    hit = hit_frame(P, cfg)
    G, BT, BF = cfg["grid"], cfg["bt"], cfg["bt_from"]
    T = tracks(P, G + [BT])
    lo, hi = Frames(lo_dir, T), Frames(hi_dir, T)
    O.mkdir(parents=True, exist_ok=True)
    stills = O / "stills"
    stills.mkdir(exist_ok=True)
    # ---- sync proof: every grid track has the same story time on every screen frame ---------------------------------
    n = min(len(T[s]) for s in G)
    sync = max(abs(T[s][i]["w"] - T[G[0]][i]["w"]) for s in G for i in range(n))
    f0 = next(i for i, f in enumerate(T[G[0]]) if abs(f["w"] - hit) < 1e-6)  # first frozen screen frame
    f1 = max(i for i, f in enumerate(T[G[0]]) if abs(f["w"] - hit) < 1e-6)
    bt_hold = [f for f in T[BT] if abs(f["w"] - hit) < 1e-6]
    bt_end_w = T[BT][-1]["w"]
    sd = O / "_split"
    sd = fresh(sd)
    k = 0
    timeline = []

    def put(img, phase):
        nonlocal k
        img.save(sd / f"{k:06d}.png", compress_level=1)
        timeline.append(phase)
        k += 1

    # A: all nine rolling in sync, slowing into the blow
    for i in range(f0):
        img = grid_img(cfg, T, lo, i)
        d = ImageDraw.Draw(img)
        if i < 36:
            banner(d, cfg["title"], H_ - 40, 30, (255, 255, 255))
        w = T[G[0]][i]["w"]
        if i > 0 and T[G[0]][i]["w"] - T[G[0]][i - 1]["w"] < 0.9:
            banner(d, f"SLOWING DOWN · all {len(G)} cameras", H_ - 40, 26)
        for s0, s1, text in cfg.get("callouts", []):
            if s0 * fps <= w <= s1 * fps:
                banner(d, text, H_ - 40, 26)
        put(img, "grid")
        if i == 0:
            img.save(stills / "cover_grid.png")
    # B: frozen — everything holds on the same story frame; cells light up one by one
    nb = f1 - f0 + 1
    for j in range(nb):
        hl = j // max(1, nb // len(G)) if j < (nb // len(G)) * len(G) else None
        img = grid_img(cfg, T, lo, f0 + j, frozen=True, hl=hl)
        d = ImageDraw.Draw(img)
        banner(d, f"TIME STOPPED · story frame {hit:.1f} ({hit / fps:.2f} s) · same instant in all {len(G)} cameras", int(H_ * STYLE.get("freeze_y", 0.5)), 30)
        if cfg.get("freeze_note"):  # optional second line (e.g. the measured gaps at the frozen frame)
            banner(d, cfg["freeze_note"], int(H_ * STYLE.get("freeze_y", 0.5)) + 48, 30, (255, 255, 255))
        put(img, "freeze_grid")
        if j == nb // 2:
            img.save(stills / "freeze_grid.png")
    # C: the bullet-time camera's cell grows to full frame, then swings round the frozen blow
    frozen = grid_img(cfg, T, lo, f0, frozen=True)
    bi = G.index(BF)
    cols = cfg.get("cols", 3)
    cw, ch = W_ // cols, H_ // ((len(G) + cols - 1) // cols)
    r0 = ((bi % cols) * cw, (bi // cols) * ch, cw, ch)
    pip = frozen.resize((W_ * 3 // 10, H_ * 3 // 10), Image.LANCZOS)
    first = hi.get(BT, T[BT][0]["t"]).resize((W_, H_), Image.LANCZOS)
    grow = 8
    for j in range(grow):
        e = (j + 1) / grow
        e = e * e * (3 - 2 * e)
        x, y = r0[0] * (1 - e), r0[1] * (1 - e)
        w_, h_ = r0[2] + (W_ - r0[2]) * e, r0[3] + (H_ - r0[3]) * e
        img = Image.eval(frozen, lambda v: int(v * (1 - 0.6 * e)))
        img.paste(first.resize((int(w_), int(h_)), Image.LANCZOS), (int(x), int(y)))
        put(img, "grow")
    hold_n = len(bt_hold)
    for j, fr in enumerate(T[BT]):
        img = hi.get(BT, fr["t"]).resize((W_, H_), Image.LANCZOS)
        d = ImageDraw.Draw(img)
        frz = abs(fr["w"] - hit) < 1e-6
        if frz:
            px, py = W_ - pip.width - 24, 24
            d.rectangle([px - 3, py - 3, px + pip.width + 2, py + pip.height + 2], fill=(240, 240, 240))
            img.paste(pip, (px, py))
            d.text((px, py + pip.height + 10), f"all {len(G)} cameras still frozen on f{hit:.1f}", fill=(240, 240, 240), font=font(20),
                   stroke_width=2, stroke_fill=(0, 0, 0))
            label(d, (40, 30), f"BULLET TIME · camera {bi + 1} leaves its frozen frame, {cfg['bt_sweep']}° round the {cfg.get('bt_what', 'blow')}", 26, (255, 216, 74))
        else:
            label(d, (40, 30), "TIME RESUMES · ×1/3", 26, (255, 216, 74))
        d.text((W_ - 40, H_ - 40), f"f{fr['w']:06.2f}", fill=(255, 255, 255), font=font(28, mono=True), anchor="rd", stroke_width=2,
               stroke_fill=(0, 0, 0))
        put(img, "bullet" if frz else "bullet_resume")
        if frz and j == hold_n // 2:
            img.save(stills / "bullet_mid.png")
    # E: back to the grid, from where the bullet-time shot left the story
    iE = next((i for i, f in enumerate(T[G[0]]) if f["w"] >= bt_end_w - 1e-6), len(T[G[0]]))
    for i in range(iE, n):
        img = grid_img(cfg, T, lo, i)
        if cfg.get("callouts_tail"):  # opt-in: keep the bang captions going after the bullet time too
            d = ImageDraw.Draw(img)
            for s0, s1, text in cfg.get("callouts", []):
                if s0 * fps <= T[G[0]][i]["w"] <= s1 * fps:
                    banner(d, text, H_ - 40, 26)
        put(img, "grid_tail")
    split = to_mp4(sd, O / "split.mp4", fps)
    # stills: every camera's frame at the freeze (clean, hi where rendered, else lo)
    for s in G:
        fr = T[s][f0]
        src = hi if (Path(hi_dir) / s / f"{hi.c[s][fr['t']]:06d}.png").exists() else lo
        src.get(s, fr["t"]).save(stills / f"freeze_{s}.png")
    # ---- cut --------------------------------------------------------------------------------------------------------
    cs, cc = fresh(O / "_cut"), fresh(O / "_cut_clean")
    k2, table, cut_seq = 0, [], []
    for shot, sel, bang in cut_rows(cfg, T, fps, hit):
        table.append({"shot": shot, "story_from_s": round(sel[0]["w"] / fps, 3), "story_to_s": round(sel[-1]["w"] / fps, 3),
                      "screen_from_s": round(k2 / fps, 2), "screen_s": round(len(sel) / fps, 2), "frames": len(sel), "bang": bang})
        for fr in sel:
            src = hi.get(shot, fr["t"])
            cut_seq.append((shot, fr))
            src.save(cc / f"{k2:06d}.png", compress_level=1)
            img, bar = letterbox(src.resize((1280, 720), Image.LANCZOS))
            d = ImageDraw.Draw(img)
            lab = cfg["labels"].get(shot, shot)
            d.text((28, bar + 14), lab, fill=rgb(cfg["colours"].get(shot, "#f0f0f0")), font=font(22), stroke_width=2, stroke_fill=(0, 0, 0))
            d.text((1280 - 28, 720 - bar - 14), f"f{fr['w']:06.2f}", fill=(230, 230, 230), font=font(20, mono=True), anchor="rd")
            if shot == BT and abs(fr["w"] - hit) < 1e-6:
                d.text((640, 720 - bar - 14), "TIME STOPPED", fill=(255, 216, 74), font=font(22), anchor="md")
            img.save(cs / f"{k2:06d}.png", compress_level=1)
            k2 += 1
    cut = to_mp4(cs, O / "cut.mp4", fps)
    # ---- stack (vertical, X layout): the cut on top (until the AI render exists), the synced grid below ----------------
    import bisect
    from tools.demo_stack import stack_video
    gw = [f["w"] for f in T[G[0]]]

    def grid_at(w):  # first grid screen frame showing story time w (the frozen grid while the cut is in bullet time)
        j = min(bisect.bisect_left(gw, w - 1e-6), len(gw) - 1)
        return grid_img(cfg, T, lo, j, frozen=abs(w - hit) < 1e-6)

    def clock(i):
        w = cut_seq[i][1]["w"]
        return (f"TIME STOPPED · {w / fps:05.2f} s · f{w:.1f}" if abs(w - hit) < 1e-6 else f"SAME SECOND · {w / fps:05.2f} s · f{w:.1f}")
    stack = stack_video(O / "stack.mp4", len(cut_seq), lambda i: hi.get(*[cut_seq[i][0], cut_seq[i][1]["t"]]),
                        lambda i: grid_at(cut_seq[i][1]["w"]), clock,
                        bottom_tag=f"ONE BLOCKOUT · {len(G)} CAMERAS · SAME SECOND", workdir=O / "_stack")
    H = O / "handoff"
    H.mkdir(exist_ok=True)
    to_mp4(cc, H / "ref_cut.mp4", fps)
    refs = {}
    N = W["frames"]
    for s, name in cfg["refs"].items():  # clean real-time clip per camera (no slow-down, no freeze)
        rd = O / f"_ref_{s}"
        rd = fresh(rd)
        src = hi if s == BT else lo
        F = T[s] if s == BT else realtime(T[s], N)
        for j, fr in enumerate(F):  # plain file copies of the rendered frames (no re-encode)
            shutil.copyfile(src.root / s / f"{src.c[s][fr['t']]:06d}.png", rd / f"{j:06d}.png")
        refs[s] = str(to_mp4(rd, H / name, fps))
    (O / "cut_table.json").write_text(json.dumps(table, indent=1))
    nums = {"cameras_in_grid": len(G), "grid_story_sync_max_diff_frames": sync, "freeze_story_frame": hit, "freeze_story_s": round(hit / fps, 3),
            "freeze_grid_frames": nb, "freeze_grid_s": round(nb / fps, 2), "bullet_hold_frames": hold_n, "bullet_hold_s": round(hold_n / fps, 2),
            "bullet_sweep_deg": cfg["bt_sweep"], "split_frames": k, "split_s": round(k / fps, 2), "cut_frames": k2, "cut_s": round(k2 / fps, 2),
            "cut_shots": len(table), "cut_points": len(table) - 1, "story_s": round(N / fps, 2),
            "split_phases": {p: timeline.count(p) for p in dict.fromkeys(timeline)}}
    (O / "numbers.json").write_text(json.dumps(nums, indent=1))
    nums["stack_frames"] = len(cut_seq)
    nums["stack_s"] = round(len(cut_seq) / fps, 2)
    (O / "numbers.json").write_text(json.dumps(nums, indent=1))
    return {"split": str(split), "cut": str(cut), "stack": str(stack), **refs}, nums


if __name__ == "__main__":
    P = ROOT / sys.argv[1]
    cmd = sys.argv[2]
    if cmd == "plan":
        plan(P)
    elif cmd == "render":
        a = sys.argv[3:]
        res = tuple(int(v) for v in (a[2] if len(a) > 2 else "640x360").split("x"))
        render(P, a[0], a[1], res, int(a[3]) if len(a) > 3 else 12)
    elif cmd == "compose":
        o, nums = compose(P, Path(sys.argv[3]), Path(sys.argv[4]), Path(sys.argv[5]))
        print(json.dumps(o, indent=1))
        print(json.dumps(nums, indent=1))
