"""Security-camera demo (demo_cctv): fixed high-corner cameras on one world composed as a 2×2 CCTV wall with a HUD
(CAM 01–04, one shared clock, REC dot, grain, scan lines, 12 fps stutter); on the final blow the feed glitches and the
picture breaks out of its CCTV cell into a cinematic bullet-time shot rendered for another project (same world).

  python3 tools/demo_cctv.py projects/<p> render <dir> [640x360] [samples]   one Blender process, every 2nd story frame
  python3 tools/demo_cctv.py projects/<p> compose <cctv_dir> <bt_project> <bt_frames_dir> <out_dir>
Setup: projects/<p>/compose.json (cams, labels, operator cut, which cell the break-out starts from, clock start).
"""
import json
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.demo_compose import font, label, letterbox, to_mp4  # noqa: E402
from tools.demo_grid import Frames, canon, tracks  # noqa: E402

from core.runtime import BLENDER  # noqa: E402
W_, H_ = 1280, 720
CW, CH = W_ // 2, H_ // 2


def fresh(d):
    """A new, empty frame folder next to d (d_2, d_3, ...): earlier frames are never deleted, a re-run just uses a new folder."""
    d, k = Path(d), 1
    while True:
        c = d if k == 1 else d.with_name(f"{d.name}_{k}")
        if not c.exists():
            c.mkdir(parents=True)
            return c
        k += 1


def render(P, outdir, res=(640, 360), samples=10, step=2):
    from tools.demo_frames import world_render
    cfg = json.loads((P / "compose.json").read_text())
    T = tracks(P, cfg["cams"])
    jobs = [{"track": str(P / "out" / s / "track.json"), "out": str(Path(outdir) / s), "frames": [f["t"] for f in T[s] if f["t"] % step == 0],
             "ev": cfg.get("ev", 0.0)} for s in cfg["cams"]]
    J = P / "out" / "cctv_render.json"
    J.write_text(json.dumps({"world": str(world_render(P)), "res": list(res), "samples": samples, "jobs": jobs}))
    t = time.time()
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(ROOT / "backends/blender/batch.py"), "--", str(J)],
                       capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:])
        raise SystemExit("blender failed")
    n = sum(len(j["frames"]) for j in jobs)
    dt = time.time() - t
    print(f"cctv: {n} frames at {res[0]}×{res[1]}, {samples} samples in {dt:.0f} s ({dt / n:.2f} s/frame)")
    return n, dt


_PAT = {}


def _patterns(size):
    """Scan-line multiply pattern and vignette mask, cached per size."""
    if size not in _PAT:
        sl = Image.new("RGB", size, (255, 255, 255))
        d = ImageDraw.Draw(sl)
        for y in range(0, size[1], 3):
            d.line([(0, y), (size[0], y)], fill=(212, 212, 212))
        vig = Image.radial_gradient("L").resize(size).point(lambda v: 255 - int(v * 0.5))
        _PAT[size] = (sl, vig)
    return _PAT[size]


def cctv_look(im, seed, size):
    """Low-colour (identity colours still read), slightly green, soft, light grain, scan lines, rolling band, vignette."""
    im = im.resize(size, Image.BILINEAR)
    im = ImageEnhance.Color(im).enhance(0.45)
    im = ImageEnhance.Contrast(im).enhance(1.1)
    im = ImageEnhance.Brightness(im).enhance(1.2)
    r, g, b = im.split()
    im = Image.merge("RGB", (r.point(lambda v: v * 0.93), g, b.point(lambda v: v * 0.9)))
    im = im.filter(ImageFilter.GaussianBlur(0.5))
    rnd = random.Random(seed)
    noise = Image.effect_noise((size[0] // 2, size[1] // 2), 40 + rnd.random() * 10).resize(size).convert("RGB")
    im = Image.blend(im, noise, 0.07)
    sl, vig = _patterns(size)
    im = ImageChops.multiply(im, sl)
    roll = (seed * 7) % size[1]  # a faint bright band rolling down
    band = im.crop((0, roll, size[0], min(size[1], roll + 10)))
    im.paste(ImageChops.add(band, Image.new("RGB", band.size, (22, 22, 22))), (0, roll))
    return Image.composite(im, Image.new("RGB", size, (0, 0, 0)), vig)


def clock(cfg, w, fps):
    s = cfg["clock_start_s"] + w / fps
    hh, mm, ss = int(s // 3600) % 24, int(s % 3600 // 60), int(s % 60)
    return f"{cfg['date']}  {hh:02d}:{mm:02d}:{ss:02d}", f"{int(w // fps):02d}:{int(w % fps):02d}"


def hud(im, cfg, cam, w, fps, k, small=True):
    d = ImageDraw.Draw(im)
    sz = 17 if small else 26
    wall, fr = clock(cfg, w, fps)
    d.text((14, 10), cfg["labels"][cam].split(" · ")[0], fill=(240, 240, 240), font=font(sz, mono=True), stroke_width=2, stroke_fill=(0, 0, 0))
    d.text((im.width - 14, 10), wall, fill=(240, 240, 240), font=font(sz - 2, mono=True), anchor="ra", stroke_width=2, stroke_fill=(0, 0, 0))
    d.text((im.width - 14, 12 + sz + 4), f"F {fr}", fill=(220, 220, 220), font=font(sz - 3, mono=True), anchor="ra", stroke_width=2, stroke_fill=(0, 0, 0))
    if (k // 12) % 2 == 0:
        r = 7 if small else 10
        d.ellipse([14, im.height - 18 - 2 * r, 14 + 2 * r, im.height - 18], fill=(230, 30, 30))
    d.text((14 + (22 if small else 30), im.height - 14), "REC", fill=(240, 240, 240), font=font(sz - 2, mono=True), anchor="ld", stroke_width=2,
           stroke_fill=(0, 0, 0))
    d.text((im.width - 14, im.height - 14), cfg["labels"][cam].split(" · ")[1].upper() if " · " in cfg["labels"][cam] else "", fill=(200, 200, 200),
           font=font(sz - 5, mono=True), anchor="rd", stroke_width=2, stroke_fill=(0, 0, 0))
    return im


def glitch(im, seed):
    rnd = random.Random(seed)
    r, g, b = im.split()
    im = Image.merge("RGB", (ImageChops.offset(r, rnd.randint(6, 18), 0), g, ImageChops.offset(b, -rnd.randint(6, 18), 0)))
    for _ in range(7):
        y, h = rnd.randint(0, im.height - 30), rnd.randint(6, 40)
        strip = im.crop((0, y, im.width, y + h))
        im.paste(ImageChops.offset(strip, rnd.randint(-80, 80), 0), (0, y))
    return im


def compose(P, cctv_dir, BP, bt_dir, O):
    cfg = json.loads((P / "compose.json").read_text())
    W = json.loads((P / "world.json").read_text())
    fps, N = W["fps"], W["frames"]
    hit = next(e["f"] for e in W["events"] if e["id"] == cfg["break_event"])
    cams = cfg["cams"]
    T = tracks(P, cams)
    BT = cfg["bt"]
    TB = tracks(BP, [BT])
    bt = Frames(bt_dir, TB)
    bfr = TB[BT]
    bt_end_w = bfr[-1]["w"]
    O.mkdir(parents=True, exist_ok=True)
    stills = O / "stills"
    stills.mkdir(exist_ok=True)

    def cc(cam, w):  # CCTV frame for story frame w: 12 fps (latest even frame at or before w)
        t = int(w) - int(w) % 2
        return Image.open(cctv_dir / cam / f"{t:06d}.png").convert("RGB")

    def quad(w, k, glitchy=False):
        img = Image.new("RGB", (W_, H_), (0, 0, 0))
        for j, cam in enumerate(cams):
            cell = hud(cctv_look(cc(cam, w), int(w) // 2 * 4 + j, (CW, CH)), cfg, cam, w, fps, k)
            if glitchy:
                cell = glitch(cell, k * 10 + j)
            img.paste(cell, ((j % 2) * CW, (j // 2) * CH))
        d = ImageDraw.Draw(img)
        d.line([(CW, 0), (CW, H_)], fill=(10, 10, 10), width=4)
        d.line([(0, CH), (W_, CH)], fill=(10, 10, 10), width=4)
        return img

    def single(cam, w, k):
        return hud(cctv_look(cc(cam, w), int(w) // 2 * 4, (W_, H_)), cfg, cam, w, fps, k, small=False)

    def breakout(cam, put, src_cell):
        """glitch -> the bullet-time picture bursts out of the CCTV cell (cam None: the wall; else that full-screen feed,
        bursting from its centre) -> bullet time (colour, letterboxed)."""
        q = quad(hit, 0) if cam is None else single(cam, hit, 0)
        for g in range(4):
            put(glitch(quad(hit, g, glitchy=g % 2 == 0) if cam is None else single(cam, hit, g), 99 + g), "glitch", hit)
        x0, y0 = ((src_cell % 2) * CW, (src_cell // 2) * CH) if cam is None else (CW // 2, CH // 2)
        first = bt.get(BT, bfr[0]["t"]).resize((W_, H_), Image.LANCZOS)
        for j in range(8):
            e = (j + 1) / 8
            e = e * e * (3 - 2 * e)
            img = Image.eval(q, lambda v: int(v * (1 - 0.7 * e)))
            w_, h_ = int(CW + (W_ - CW) * e), int(CH + (H_ - CH) * e)
            img.paste(first.resize((w_, h_), Image.LANCZOS), (int(x0 * (1 - e)), int(y0 * (1 - e))))
            put(img, "break_out", hit)
        for fr in bfr:
            img, bar = letterbox(bt.get(BT, fr["t"]).resize((W_, H_), Image.LANCZOS))
            d = ImageDraw.Draw(img)
            frz = abs(fr["w"] - hit) < 1e-6
            d.text((30, bar + 14), "CINEMA CAMERA · bullet time" + (" · time stopped" if frz else " · ×1/3"), fill=(255, 216, 74), font=font(22),
                   stroke_width=2, stroke_fill=(0, 0, 0))
            d.text((W_ - 30, H_ - bar - 14), f"F {int(fr['w'] // fps):02d}:{int(fr['w'] % fps):02d}", fill=(230, 230, 230), font=font(20, mono=True),
                   anchor="rd")
            put(img, "bullet", fr["w"])

    # ---- split: the CCTV wall in real time, the break-out, back to the wall -------------------------------------------
    sd = O / "_split"
    sd = fresh(sd)
    ph = []

    def put_s(img, p, w=None):
        img.save(sd / f"{len(ph):06d}.png", compress_level=1)
        ph.append(p)

    w = 0
    while w < hit - 1e-6:
        img = quad(w, len(ph))
        if w == 0:
            img.save(stills / "cover_cctv_wall.png")
        for s0, s1, text in cfg.get("callouts", []):
            if s0 * fps <= w <= s1 * fps:
                label(ImageDraw.Draw(img), (W_ // 2, H_ - 26), text, 20, (255, 216, 74), anchor="mm")
        if abs(w - cfg["still_w"]) < 0.5:
            img.save(stills / "cctv_wall_lightsout.png")
        put_s(img, "wall")
        w += 1
    hit_wall = quad(hit, 0)
    hit_wall.save(stills / "cctv_wall_hit.png")
    breakout(None, put_s, cfg["break_from"])
    Image.open(sd / f"{ph.index('bullet') + ph.count('bullet') // 2:06d}.png").save(stills / "cctv_breakout_bullet.png")
    w = int(bt_end_w) + 1
    while w < N:
        put_s(quad(w, len(ph)), "wall_tail")
        w += 1
    split = to_mp4(sd, O / "split.mp4", fps)
    # ---- cut: one feed at a time, an operator jumping between cameras, then the break-out ------------------------------
    cd_ = O / "_cut"
    cd_ = fresh(cd_)
    pc, table, pcw = [], [], []

    def put_c(img, p, w):
        img.save(cd_ / f"{len(pc):06d}.png", compress_level=1)
        pc.append(p)
        pcw.append(w)

    for cam, s0, s1, bang in cfg["cut"]:
        table.append({"shot": cam, "story_from_s": s0, "story_to_s": round(min(s1, hit / fps), 3), "screen_from_s": round(len(pc) / fps, 2), "bang": bang})
        for w in range(int(round(s0 * fps)), min(int(round(s1 * fps)), int(hit) + 1)):
            if w >= hit:
                break
            img = hud(cctv_look(cc(cam, w), w // 2 * 4, (W_, H_)), cfg, cam, w, fps, len(pc), small=False)
            put_c(img, "feed", w)
        table[-1]["screen_s"] = round(len(pc) / fps - table[-1]["screen_from_s"], 2)
    table.append({"shot": BT, "story_from_s": round(hit / fps, 3), "story_to_s": round(bt_end_w / fps, 3), "screen_from_s": round(len(pc) / fps, 2),
                  "bang": "the feed glitches, the picture breaks out into a cinema camera: bullet time"})
    q0 = len(pc)

    breakout(cfg["cut"][-1][0], put_c, cfg["break_from"])  # the cut breaks out of the full-screen feed it was on
    table[-1]["screen_s"] = round((len(pc) - q0) / fps, 2)
    last = cfg["cut_tail"]
    table.append({"shot": last, "story_from_s": round(bt_end_w / fps, 3), "story_to_s": round(N / fps, 2), "screen_from_s": round(len(pc) / fps, 2),
                  "bang": "back to the security feed: red is down"})
    for w in range(int(bt_end_w) + 1, N):
        put_c(hud(cctv_look(cc(last, w), w // 2 * 4, (W_, H_)), cfg, last, w, fps, len(pc), small=False), "feed_tail", w)
    table[-1]["screen_s"] = round(len(pc) / fps - table[-1]["screen_from_s"], 2)
    cut = to_mp4(cd_, O / "cut.mp4", fps)
    (O / "cut_table.json").write_text(json.dumps(table, indent=1))
    # ---- stack (vertical, X layout): the cut on top (until the AI render exists), the synced CCTV wall below ------------
    from tools.demo_stack import stack_video

    def clock(i):
        w = pcw[i]
        return f"SAME SECOND · {w / fps:05.2f} s" + ("  · TIME STOPPED" if pc[i] == "bullet" and abs(w - hit) < 1e-6 else "")
    stack = stack_video(O / "stack.mp4", len(pc), lambda i: Image.open(cd_ / f"{i:06d}.png"), lambda i: quad(pcw[i], i), clock,
                        bottom_tag=f"ONE BLOCKOUT · {len(cams)} CAMERAS · SAME SECOND", workdir=O / "_stack")
    # ---- handoff: clean CCTV views (no HUD, no grade) ------------------------------------------------------------------
    H = O / "handoff"
    H.mkdir(exist_ok=True)
    refs = {}
    for cam in cams:
        rd = O / f"_ref_{cam}"
        rd = fresh(rd)
        for w in range(N):  # 12 fps source: each rendered frame copied twice
            shutil.copyfile(cctv_dir / cam / f"{int(w) - int(w) % 2:06d}.png", rd / f"{w:06d}.png")
        refs[cam] = str(to_mp4(rd, H / f"ref_{cam}.mp4", fps))
        cc(cam, int(hit) - int(hit) % 2).save(H / f"view_{cam}_hit.png")
    nums = {"cams": len(cams), "story_s": round(N / fps, 2), "break_story_frame": hit, "break_story_s": round(hit / fps, 3),
            "split_frames": len(ph), "split_s": round(len(ph) / fps, 2), "cut_frames": len(pc), "cut_s": round(len(pc) / fps, 2),
            "cut_shots": len(table), "cut_points": len(table) - 1, "split_phases": {p: ph.count(p) for p in dict.fromkeys(ph)},
            "cctv_fps": fps / 2, "bullet_frames": len(bfr), "stack_frames": len(pc), "stack_s": round(len(pc) / fps, 2)}
    (O / "numbers.json").write_text(json.dumps(nums, indent=1))
    return {"split": str(split), "cut": str(cut), "stack": str(stack), **refs}, nums


if __name__ == "__main__":
    P = ROOT / sys.argv[1]
    if sys.argv[2] == "render":
        a = sys.argv[3:]
        render(P, a[0], tuple(int(v) for v in (a[1] if len(a) > 1 else "640x360").split("x")), int(a[2]) if len(a) > 2 else 10)
    else:
        o, nums = compose(P, Path(sys.argv[3]), ROOT / sys.argv[4], Path(sys.argv[5]), Path(sys.argv[6]))
        print(json.dumps(o, indent=1))
        print(json.dumps(nums, indent=1))
