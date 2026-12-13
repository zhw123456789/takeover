"""Compose the multi-camera demo from rendered shots of ONE world (no ffmpeg: PIL frames -> tools/frames2mp4.swift).

  split   1920×1080 2×2, all cells on the same screen clock (bullet time slows all four together):
          top-left COP, bottom-left GETAWAY, top-right HELI, bottom-right = the white-box world seen from high above like
          a tabletop model (tilt-shift), with each rolling camera drawn as a small body + translucent frustum, and a row
          of thumbnails showing what each of those cameras hands to the video model at this instant
  cut     an edit across cameras from a cut list [(shot, story_from_s, story_to_s), ...] -> 2.39:1 letterboxed + labels,
          and the same cut clean (no bars, no labels) for the video model
  refs    per camera, the clean real-time clip (slow-motion frames skipped) for the video model

python3 tools/demo_compose.py projects/demo_chase <frames_dir> <out_dir>   (see demo_chase/compose.json for the setup)
"""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = "/System/Library/Fonts/Helvetica.ttc"
MONO = "/System/Library/Fonts/Menlo.ttc"
CW, CH = 960, 540  # one cell of the 2×2


def font(size, mono=False):
    try:
        return ImageFont.truetype(MONO if mono else FONT, size)
    except OSError:
        return ImageFont.load_default()


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def basis(fr):
    """Camera frame (forward, right, up) of a track frame; +right is screen right."""
    c, lk = fr["cam"], fr["look"]
    f = [lk[i] - c[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in f)) or 1.0
    f = [v / n for v in f]
    r = [-f[2], 0.0, f[0]]
    rn = math.hypot(r[0], r[2]) or 1.0
    r = [v / rn for v in r]
    u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
    return f, r, u


def project(fr, p, aspect=16 / 9, clip=True):
    """Screen position of world point p in a camera frame: (sx, sy) in [-1, 1] when on screen (sy up), else None.
    clip=False returns any point in front of the camera (for drawing gizmos that run off screen)."""
    f, r, u = basis(fr)
    d = [p[i] - fr["cam"][i] for i in range(3)]
    zf = sum(d[i] * f[i] for i in range(3))
    if zf <= 0.1:
        return None
    k = fr["focal"] / 18.0  # 36 mm horizontal sensor
    sx = sum(d[i] * r[i] for i in range(3)) / zf * k
    sy = sum(d[i] * u[i] for i in range(3)) / zf * k * aspect
    return (sx, sy) if not clip or (abs(sx) <= 1 and abs(sy) <= 1) else None


def px(s, size):
    return ((s[0] + 1) / 2 * size[0], (1 - s[1]) / 2 * size[1])


def car_poly(x, z, yaw, w, l):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return [(x + px_ * c + pz * s, z - px_ * s + pz * c) for px_, pz in ((w / 2, l / 2), (-w / 2, l / 2), (-w / 2, -l / 2), (w / 2, -l / 2))]


def visible(fr, veh_row, kind):
    """Any of the vehicle's box corners on screen (occlusion not tested)."""
    from core.vehicle import KINDS
    K = KINDS[kind]
    x, z, yaw = veh_row[:3]
    return any(project(fr, (cx, y, cz)) for (cx, cz) in car_poly(x, z, yaw, K["w"], K["l"]) for y in (0.3, 2.0))


def hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])  # noqa: E731
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def gizmo(view, size, fr, length, body=3.0, aspect=16 / 9):
    """A rolling camera as seen from `view`: body polygon + 4 frustum side triangles, in pixels (None parts skipped).
    aspect: of the picture `view` is drawn into (e.g. a 640×540 grid cell)."""
    f, r, u = basis(fr)
    c = fr["cam"]
    hw = length * 18.0 / fr["focal"]
    hh = hw * 9 / 16
    far = [[c[i] + f[i] * length + r[i] * sx * hw + u[i] * sy * hh for i in range(3)] for sx, sy in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    P = lambda q: (lambda s: px(s, size) if s else None)(project(view, q, aspect, clip=False))  # noqa: E731
    apex, fp = P(c), [P(q) for q in far]
    sides = [(apex, fp[k], fp[(k + 1) % 4]) for k in range(4)] if apex and all(fp) else []
    bw, bh, bl = 0.55 * body, 0.4 * body, 0.8 * body  # box behind the lens
    corners = [[c[i] - f[i] * bl * (1 + sl) / 2 + r[i] * sx * bw / 2 + u[i] * sy * bh / 2 for i in range(3)]
               for sl in (-1, 1) for sx in (-1, 1) for sy in (-1, 1)]
    cp = [P(q) for q in corners]
    return (hull(cp) if all(cp) else []), sides, apex


def tilt_shift(img, focus_y, band=0.14, ramp=0.22, radius=5):
    """Miniature look: sharp horizontal band around focus_y (0..1), increasingly blurred above and below."""
    w, h = img.size
    blur = img.filter(ImageFilter.GaussianBlur(radius))
    m = Image.new("L", (1, h))
    for y in range(h):
        d = max(0.0, abs(y / h - focus_y) - band) / ramp
        m.putpixel((0, y), int(255 * min(1.0, d)))
    return Image.composite(blur, img, m.resize((w, h)))


def model_cell(src, view, cams, thumbs, focus):
    """Bottom-right cell. src: the rendered overview (any size, 16:9); view: its track frame;
    cams: [(label, colour, track frame, frustum length, (label dx, dy))]; thumbs: [(label, colour, clean frame image)]."""
    img = tilt_shift(src.convert("RGB").resize((CW, CH), Image.LANCZOS), focus).convert("RGBA")
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    tops = []
    for lab, col, fr, L, off in cams:
        body, sides, apex = gizmo(view, (CW, CH), fr, L)
        c = rgb(col)
        for tri in sides:
            od.polygon(tri, fill=(*c, 40))
        for tri in sides:
            od.line([tri[0], tri[1]], fill=(*c, 190), width=2)
            od.line([tri[1], tri[2]], fill=(*c, 120), width=1)
        if body:
            od.polygon(body, fill=(*[int(v * 0.55) for v in c], 255), outline=(*c, 255))
        if apex:
            tops.append((lab, c, (apex[0] + off[0], apex[1] + off[1])))
    img = Image.alpha_composite(img, over)
    d = ImageDraw.Draw(img)
    for lab, c, (x, y) in tops:
        d.text((x, y), lab, fill=(*c, 255), font=font(19), stroke_width=3, stroke_fill=(0, 0, 0))
    tw, th, gap = 184, 104, 10  # thumbnails: a row in the bottom-right corner (the start of the chase is bottom-left)
    y0 = CH - th - 12
    xr = CW - 12 - 3 * tw - 2 * gap
    d.text((CW - 12, y0 - 30), "what each camera sends to the video model", fill=(225, 225, 225), font=font(16), stroke_width=2,
           stroke_fill=(0, 0, 0), anchor="rs")
    for k, (lab, col, im) in enumerate(thumbs):
        x0 = xr + k * (tw + gap)
        d.rectangle([x0 - 3, y0 - 3, x0 + tw + 2, y0 + th + 2], fill=rgb(col))
        img.paste(im.convert("RGB").resize((tw, th), Image.LANCZOS), (x0, y0))
        d.text((x0 + 6, y0 + 4), lab, fill=rgb(col), font=font(15), stroke_width=2, stroke_fill=(0, 0, 0))
    return img.convert("RGB")


def label(d, xy, text, size=22, col=(240, 240, 240), box=True, anchor="la"):
    f = font(size)
    l, t, r, b = d.textbbox(xy, text, font=f, anchor=anchor)
    if box:
        d.rectangle([l - 10, t - 6, r + 10, b + 6], fill=(0, 0, 0))
    d.text(xy, text, fill=col, font=f, anchor=anchor)


def tc(sec):
    return f"00:{int(sec):02d}.{int((sec % 1) * 100):02d}"


def to_mp4(frames_dir, mp4, fps):
    r = subprocess.run(["swift", str(ROOT / "tools/frames2mp4.swift"), str(frames_dir), str(mp4), str(fps)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-500:])
    return mp4


def letterbox(img, ratio=2.39):
    w, h = img.size
    bar = int(round((h - w / ratio) / 2))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, bar], fill=(0, 0, 0))
    d.rectangle([0, h - bar, w, h], fill=(0, 0, 0))
    return img, bar


def realtime(frames, n):
    """One screen frame per story frame 0..n-1 (skips the extra frames a slow-motion window adds)."""
    out, j = [], 0
    for k in range(n):
        while j + 1 < len(frames) and abs(frames[j + 1]["w"] - k) <= abs(frames[j]["w"] - k):
            j += 1
        out.append(frames[j])
    return out


def split_frame(cfg, W, T, R, i):
    """One 1920×1080 frame of the 2×2 split at screen frame i (all cells share the screen clock)."""
    S, fps, N = cfg["split"], W["fps"], W["frames"]
    frame = lambda s, t: Image.open(R / s / f"{t:06d}.png")  # noqa: E731
    cells = [(S["top_left"], 0, 0), (S["bottom_left"], 0, CH), (S["top_right"], CW, 0)]
    ref = T[S["model"]]
    fr_m = ref[i]
    w = fr_m["w"]
    slow = 0 < i < len(ref) - 1 and (ref[i + 1]["w"] - ref[i - 1]["w"]) < 1.2
    img = Image.new("RGB", (1920, 1080), (0, 0, 0))
    for shot, x, y in cells:
        img.paste(frame(shot, T[shot][i]["t"]).convert("RGB").resize((CW, CH), Image.LANCZOS), (x, y))
    cams = [(cfg["gizmo_labels"][s], cfg["colours"][s], T[s][i], cfg["frustum_m"][s], cfg["gizmo_offset"][s]) for s in S["gizmos"]]
    thumbs = [(cfg["gizmo_labels"][s], cfg["colours"][s], frame(s, T[s][i]["t"])) for s in S["gizmos"]]
    rv = W["vehicles"][S["focus_on"]]["track"][min(int(round(w)), N - 1)]
    fs = project(fr_m, (rv[0], 1.0, rv[1]), clip=False)
    focus = min(0.75, max(0.2, (1 - fs[1]) / 2)) if fs else 0.45
    img.paste(model_cell(frame(S["model"], fr_m["t"]), fr_m, cams, thumbs, focus), (CW, CH))
    d = ImageDraw.Draw(img)
    d.line([(0, CH), (1920, CH)], fill=(235, 235, 235), width=2)
    d.line([(CW, 0), (CW, 1080)], fill=(235, 235, 235), width=2)
    for shot, x, y in cells + [(S["model"], CW, CH)]:
        label(d, (x + 20, y + 16), cfg["labels"][shot], 24, rgb(cfg["colours"][shot]))
        d.text((x + CW - 160, y + 16), tc(w / fps), fill=(255, 255, 255), font=font(26, mono=True), stroke_width=2, stroke_fill=(0, 0, 0))
    if slow:
        label(d, (CW, CH - 46), "BULLET TIME ×5 · all cameras", 26, (255, 216, 74), anchor="mm")
    for s0, s1, text in cfg.get("callouts", []):
        if s0 <= w / fps <= s1:
            label(d, (CW, CH + 120), text, 30, (255, 216, 74), anchor="mm")  # below the cell labels and timecodes
    return img


def run(P, R, O):
    """P project dir, R rendered frames dir (R/<shot>/NNNNNN.png), O output dir."""
    sys.path.insert(0, str(ROOT))
    cfg = json.loads((P / "compose.json").read_text())
    W = json.loads((P / "world.json").read_text())
    fps, N = W["fps"], W["frames"]
    T = {s: json.loads((P / "out" / s / "track.json").read_text())["frames"] for s in cfg["shots"]}
    S = cfg["split"]
    O.mkdir(parents=True, exist_ok=True)
    frame = lambda s, t: Image.open(R / s / f"{t:06d}.png")  # noqa: E731
    ref = T[S["model"]]
    sd = O / "_split"
    sd.mkdir(exist_ok=True)
    out, stills = {}, O / "stills"
    stills.mkdir(exist_ok=True)
    near = min(ref, key=lambda fr: abs(fr["w"] - cfg["stills_frame"]))["t"]
    for i, fr_m in enumerate(ref):
        img = split_frame(cfg, W, T, R, i)
        img.save(sd / f"{i:06d}.png")
        if i == 0:
            img.save(stills / "split_cover.png")
        if fr_m["t"] == near:
            img.save(stills / "split_nearmiss.png")
    out["split"] = to_mp4(sd, O / "split.mp4", fps)
    for s in cfg["stills"]:  # clean frames of every camera at the near miss
        fr = min(T[s], key=lambda f: abs(f["w"] - cfg["stills_frame"]))
        shutil.copyfile(R / s / f"{fr['t']:06d}.png", stills / f"{s}_nearmiss.png")
    # the edit: [(shot, story_from_s, story_to_s)] -> styled (2.39:1, labels) + clean (for the video model)
    cs, cc = O / "_cut", O / "_cut_clean"
    cs.mkdir(exist_ok=True)
    cc.mkdir(exist_ok=True)
    k, table = 0, []
    for shot, s0, s1, *bang in cfg["cut"]:
        rows = [fr for fr in T[shot] if s0 * fps <= fr["w"] < s1 * fps]
        table.append({"shot": shot, "story_from_s": s0, "story_to_s": s1, "screen_from_s": round(k / fps, 2),
                      "screen_s": round(len(rows) / fps, 2), "bang": bang[0] if bang else ""})
        for fr in rows:
            src = frame(shot, fr["t"]).convert("RGB")
            src.save(cc / f"{k:06d}.png")
            img, bar = letterbox(src.resize((1920, 1080), Image.LANCZOS))
            d = ImageDraw.Draw(img)
            d.text((40, bar + 22), cfg["labels"][shot], fill=rgb(cfg["colours"][shot]), font=font(30), stroke_width=2, stroke_fill=(0, 0, 0))
            d.text((1920 - 230, 1080 - bar - 56), tc(fr["w"] / fps), fill=(235, 235, 235), font=font(28, mono=True))
            img.save(cs / f"{k:06d}.png")
            k += 1
    out["cut"] = to_mp4(cs, O / "cut.mp4", fps)
    H = O / "handoff"
    H.mkdir(exist_ok=True)
    out["ref_cut"] = to_mp4(cc, H / "ref_cut.mp4", fps)
    for s, name in cfg["refs"].items():  # one clean real-time clip per camera
        rd = O / f"_ref_{s}"
        rd.mkdir(exist_ok=True)
        for j, fr in enumerate(realtime(T[s], N)):
            shutil.copyfile(R / s / f"{fr['t']:06d}.png", rd / f"{j:06d}.png")
        out[name] = to_mp4(rd, H / name, fps)
    (O / "cut_table.json").write_text(json.dumps(table, indent=1))
    return out, table


if __name__ == "__main__":
    P, R, O = (Path(a) for a in sys.argv[1:4])
    o, t = run(P, R, O)
    print(json.dumps({k: str(v) for k, v in o.items()}, indent=1))
