"""grade: finishing looks on the rendered frame, picked by name — a colour grade (teal_orange, bw, duotone, high_key,
low_key), film grain, vignette, chromatic aberration, light leak, fisheye (barrel distortion of the frame), tilt-shift
(miniature: blurred top and bottom bands) and a saturation push. Every look is opt-in; any mix of them fits in one
style object; several grade objects stack in list order (e.g. bw for a flashback stretch + grain over the whole film).

Nothing is re-cut and nothing is re-rendered: `finalize` (core/styles.apply, after every style) puts a "grade" entry on
each final segment that overlaps [from, to) — {"by", "w0", "w1", <look params>} — and tools/director.py frame_image
grades the finished frame (after split / CCTV HUD / transition, before letterbox, so the bars stay pure black) when the
frame's story frame lies in [w0, w1). Segments without a grade entry compose exactly as before.

Inside one grade object the order is fixed, like a real chain: lens first (fisheye → tilt_shift → aberration), then
colour (look → saturation), then light on top (light_leak → vignette), grain last.
Grain and the light leak are deterministic: seeded by the story frame (and the shot's track frame, so a freeze frame
still has live grain); the leak drifts along its edge with story time. Same frame twice → identical pixels."""
import math

VERSION = "0.1"
SUMMARY = ("finishing looks on the rendered frame: colour grade (teal_orange / bw / duotone / high_key / low_key), grain, "
           "vignette, chromatic aberration, light leak, fisheye, tilt-shift; whole film or a stretch")
LOOKS = ("teal_orange", "bw", "duotone", "high_key", "low_key")
EDGES = ("left", "right", "top", "bottom")
DUOTONE = ["#14213d", "#f2b84b"]  # default duotone: ink blue shadows → old-gold highlights
PARAMS = {
    "look": {"type": "choice", "choices": list(LOOKS), "default": None,
             "help": "colour grade: teal_orange 青橙 (teal shadows, warm skin / highlights), bw 黑白, duotone 双色调 (two colours), "
                     "high_key 高调 (lifted, low contrast), low_key 低调 (crushed blacks, high contrast)"},
    "amount": {"type": "number", "min": 0.0, "max": 1.0, "default": None, "help": "strength of the colour look (default 1 = full)"},
    "colors": {"type": "list", "default": None,
               "help": f"duotone only: [shadow colour, highlight colour] as \"#rrggbb\" (default {DUOTONE})"},
    "saturation": {"type": "number", "min": -1.0, "max": 1.0, "default": None,
                   "help": "extra saturation (+0.4 = punchy / the miniature look with tilt_shift, -0.5 = washed out)"},
    "grain": {"type": "number", "min": 0.0, "max": 1.0, "default": None, "help": "film grain 胶片颗粒 strength (0.3 = visible, 1 = heavy)"},
    "vignette": {"type": "number", "min": 0.0, "max": 1.0, "default": None, "help": "暗角: corners darker (0.5 = classic, 1 = heavy)"},
    "aberration": {"type": "number", "min": 0.0, "max": 1.0, "default": None,
                   "help": "色差 chromatic aberration: red / blue split growing toward the edges (0.5 = noticeable, 1 = strong)"},
    "light_leak": {"type": "number", "min": 0.0, "max": 1.0, "default": None,
                   "help": "漏光: a warm soft blotch from one edge that drifts with time (0.5 = clear, 1 = burns in)"},
    "leak_edge": {"type": "choice", "choices": list(EDGES), "default": None, "help": "light_leak only: the edge it comes from (default left)"},
    "fisheye": {"type": "number", "min": 0.0, "max": 1.0, "default": None,
                "help": "鱼眼: barrel distortion of the frame, straight lines bow outward (0.5 = clear, 1 = strong); best on a ~14 mm shot"},
    "tilt_shift": {"type": "number", "min": 0.0, "max": 1.0, "default": None,
                   "help": "移轴: blur of the top and bottom bands around a sharp band (0.6 = miniature)"},
    "focus_y": {"type": "number", "min": 0.05, "max": 0.95, "default": None,
                "help": "tilt_shift only: height of the sharp band's centre, 0 = top, 1 = bottom (default 0.55)"},
    "focus_h": {"type": "number", "min": 0.02, "max": 0.8, "default": None,
                "help": "tilt_shift only: height of the sharp band as a fraction of the frame (default 0.2)"},
    "from": {"type": "time", "default": None, "help": "start of the graded stretch (default the start of the film)"},
    "to": {"type": "time", "default": None, "help": "end of the graded stretch (default the end of the film)"},
}
EFFECTS = ("look", "saturation", "grain", "vignette", "aberration", "light_leak", "fisheye", "tilt_shift")
EXAMPLE = {"style": "grade", "look": "teal_orange", "amount": 0.8, "grain": 0.3, "vignette": 0.4}
EXAMPLES = [
    {"style": "grade", "look": "teal_orange", "amount": 0.8},
    {"style": "grade", "look": "bw", "from": "event:near_miss_truck-1s", "to": "event:near_miss_truck+1s"},
    {"style": "grade", "look": "duotone", "colors": ["#14213d", "#f2b84b"]},
    {"style": "grade", "look": "high_key", "amount": 0.7},
    {"style": "grade", "look": "low_key", "amount": 0.8},
    {"style": "grade", "grain": 0.4},
    {"style": "grade", "vignette": 0.6},
    {"style": "grade", "aberration": 0.6},
    {"style": "grade", "light_leak": 0.6, "leak_edge": "left"},
    {"style": "grade", "fisheye": 0.6},
    {"style": "grade", "tilt_shift": 0.7, "focus_y": 0.6, "focus_h": 0.2, "saturation": 0.4},
]


def _hex(c):
    if not (isinstance(c, str) and len(c) == 7 and c[0] == "#"):
        raise ValueError
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def validate(a, world, pdir):
    from core.styles import StyleError
    on = [k for k in EFFECTS if a.get(k)]
    if not on:
        raise StyleError("grade: pick at least one look, e.g. {\"style\": \"grade\", \"look\": \"teal_orange\"} or \"grain\": 0.3 "
                         f"(looks: {', '.join(LOOKS)}; effects: grain, vignette, aberration, light_leak, fisheye, tilt_shift, saturation)")
    if a["amount"] is not None and not a["look"]:
        raise StyleError("grade: 'amount' is the strength of the colour 'look'; add a look (" + ", ".join(LOOKS) + ") or drop it")
    if a["colors"] is not None:
        if a["look"] != "duotone":
            raise StyleError(f"grade: 'colors' is only for look \"duotone\" (got look {a['look']!r}); drop it")
        try:
            if len(a["colors"]) != 2:
                raise ValueError
            [_hex(c) for c in a["colors"]]
        except (ValueError, TypeError):
            raise StyleError(f"grade: 'colors' must be two colours [shadows, highlights] like [\"#14213d\", \"#f2b84b\"], got {a['colors']}") from None
    if a["leak_edge"] is not None and not a["light_leak"]:
        raise StyleError("grade: 'leak_edge' is only for 'light_leak'; add \"light_leak\": 0.5 or drop it")
    for k in ("focus_y", "focus_h"):
        if a[k] is not None and not a["tilt_shift"]:
            raise StyleError(f"grade: '{k}' is only for 'tilt_shift'; add \"tilt_shift\": 0.6 or drop it")
    if a["from"] is not None and a["to"] is not None and world.t(a["to"]) - world.t(a["from"]) < 1:
        raise StyleError(f"grade: 'to' must come after 'from' (story f{world.t(a['from']):.0f} → f{world.t(a['to']):.0f})")


def _range(a, C):
    return (C.t(a["from"]) if a["from"] is not None else 0.0), (C.t(a["to"]) if a["to"] is not None else C.end + 1)


def entry(a, by, w0, w1):
    """The per-segment grade entry: the range + only the looks that are on."""
    e = {"by": by, "w0": round(w0, 3), "w1": round(w1, 3)}
    for k in PARAMS:
        if k not in ("from", "to") and a.get(k) is not None:
            e[k] = a[k]
    return e


def expand(a, C):
    """Nothing to re-cut: remember the request; finalize marks the final segments."""
    if not hasattr(C, "grades"):
        C.grades = []
    C.grades.append((C.index, a))


def finalize(C):
    for by, a in getattr(C, "grades", []):
        w0, w1 = _range(a, C)
        e = entry(a, by, w0, w1)
        for i, s in enumerate(C.segs):
            if s["out"] > w0 + 1e-6 and s["in"] < w1 - 1e-6:
                C.segs[i] = {**s, "grade": [g for g in s.get("grade", []) if g["by"] != by] + [e]}


def _what(e):
    parts = []
    if e.get("look"):
        parts.append(e["look"] + (f" {e['amount']:g}" if e.get("amount") is not None else ""))
    parts += [f"{k} {e[k]:g}" for k in EFFECTS[1:] if e.get(k)]
    return " + ".join(parts)


def checks(a, C, timeline):
    w0, w1 = _range(a, C)
    over = [s for s in timeline if s["out"] > w0 + 1e-6 and s["in"] < w1 - 1e-6]
    mine = [s for s in over if any(g["by"] == C.index for g in s.get("grade", []))]
    secs = sum(s["screen_s"] for s in mine)
    if not over or len(mine) != len(over):
        return [("✗", f"{len(mine)}/{len(over)} segments in story f{w0:.0f}–f{w1:.0f} carry the grade → apply again")]
    e = next(g for g in mine[0]["grade"] if g["by"] == C.index)
    whole = a["from"] is None and a["to"] is None
    rows = [("✓", f"graded {_what(e)} on {len(mine)} segments ({secs:.1f} s, {'the whole film' if whole else f'story f{w0:.0f}–f{w1:.0f}'})")]
    if a["fisheye"]:
        long_ = sorted({s["shot"] for s in mine if s.get("focal", 0) > 24})
        rows.append(("⚠" if long_ else "✓", f"fisheye on {len(long_)} shots with a lens over 24 mm" + (
            f" ({', '.join(long_[:4])}): fisheye reads as a wide lens; it looks best on a ~14 mm shot" if long_ else " (all wide)")))
    if not whole and secs < 1.0:
        rows.append(("⚠", f"the graded stretch is only {secs:.2f} s on screen: a look shorter than a second reads as a glitch"))
    return rows


# ---- the image maths (numpy, float RGB in 0..1) ----------------------------------------------------------------------
def _lum(x):
    return x[..., 0] * 0.2126 + x[..., 1] * 0.7152 + x[..., 2] * 0.0722


def _sample(x, xs, ys):
    """Bilinear sample of x (H×W×C) at float pixel coordinates xs, ys (H×W), clamped to the edge."""
    import numpy as np
    H, W = x.shape[:2]
    xs = np.clip(xs, 0, W - 1)
    ys = np.clip(ys, 0, H - 1)
    x0 = np.floor(xs).astype(np.int32)
    y0 = np.floor(ys).astype(np.int32)
    x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1)
    fx, fy = (xs - x0)[..., None], (ys - y0)[..., None]
    top = x[y0, x0] * (1 - fx) + x[y0, x1] * fx
    bot = x[y1, x0] * (1 - fx) + x[y1, x1] * fx
    return top * (1 - fy) + bot * fy


def _grid(H, W):
    import numpy as np
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float64)
    return xs, ys


def fisheye(x, a):
    """Barrel distortion that keeps the corners in the corners: r_src = r (1 + k r²) / (1 + k), r = 1 at the corners."""
    H, W = x.shape[:2]
    xs, ys = _grid(H, W)
    cx, cy = (W - 1) / 2, (H - 1) / 2
    R = math.hypot(cx, cy)
    u, v = (xs - cx) / R, (ys - cy) / R
    r2 = u * u + v * v
    k = 0.9 * a
    s = (1 + k * r2) / (1 + k)
    return _sample(x, cx + u * s * R, cy + v * s * R)


def _blur(x, radius):
    import numpy as np
    from PIL import Image, ImageFilter
    if radius < 0.3:
        return x
    im = Image.fromarray(np.clip(x * 255 + 0.5, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float64) / 255


def tilt_shift(x, a, fy, fh):
    """Sharp band of height fh centred at fy; blur grows with the distance from it (two blur levels, blended)."""
    import numpy as np
    H = x.shape[0]
    b1, b2 = _blur(x, a * H * 0.008), _blur(x, a * H * 0.022)
    y = (np.arange(H) + 0.5) / H
    m = np.clip((np.abs(y - fy) - fh / 2) / 0.18, 0, 1)[:, None, None]
    lo = x + (b1 - x) * np.clip(2 * m, 0, 1)
    return lo + (b2 - lo) * np.clip(2 * m - 1, 0, 1)


def aberration(x, a):
    """Red scaled outward, blue inward around the centre: the split is 0 at the centre and grows toward the edges."""
    import numpy as np
    H, W = x.shape[:2]
    xs, ys = _grid(H, W)
    cx, cy = (W - 1) / 2, (H - 1) / 2
    s = 0.012 * a
    out = x.copy()
    out[..., 0] = _sample(x[..., :1], cx + (xs - cx) * (1 - s), cy + (ys - cy) * (1 - s))[..., 0]
    out[..., 2] = _sample(x[..., 2:], cx + (xs - cx) * (1 + s), cy + (ys - cy) * (1 + s))[..., 0]
    return np.clip(out, 0, 1)


def _sat(x, s):
    L = _lum(x)[..., None]
    return L + (x - L) * (1 + s)


def look(x, name, a, colors=None):
    import numpy as np
    L = _lum(x)[..., None]
    if name == "bw":
        y = np.repeat(np.clip(0.5 + (L - 0.5) * 1.12, 0, 1), 3, axis=2)  # a touch of contrast, like a b/w print
    elif name == "duotone":
        c0, c1 = (np.array(_hex(c), dtype=np.float64) / 255 for c in (colors or DUOTONE))
        t = np.clip(0.5 + (L - 0.5) * 1.1, 0, 1)
        y = c0 * (1 - t) + c1 * t
    elif name == "teal_orange":
        sh = np.clip(1 - L / 0.55, 0, 1) ** 1.2  # shadow weight: 1 in the blacks, 0 from the upper mids up
        hi = np.clip((L - 0.35) / 0.65, 0, 1) ** 1.2  # highlight weight
        y = x + (L - x) * sh * 0.9  # take the colour out of the shadows first, so they can go teal even in a warm frame
        teal, orange = np.array([-0.08, 0.11, 0.22]), np.array([0.12, 0.02, -0.10])
        y = y + sh * teal * (0.35 + 1.6 * L) + hi * orange
        y = _sat(np.clip(y, 0, 1), 0.2)
        y = y + (y - 0.5) * 0.08  # a gentle S: a little more contrast
    elif name == "high_key":
        y = 0.22 + x * 0.78  # lift the blacks
        y = 0.62 + (y - 0.62) * 0.7  # flatten contrast around a bright middle
        y = np.clip(_sat(y, -0.15), 0, 1) ** 0.75
    elif name == "low_key":
        y = np.clip((x - 0.10) / 0.90, 0, 1) ** 1.7  # crush the blacks, sink the mids, keep the highlights
        y = _sat(y, 0.1)
    else:
        return x
    return np.clip(y if a >= 1 else x + (y - x) * a, 0, 1)


def light_leak(x, a, edge, w, fps):
    """A warm soft blotch just outside one edge, sliding along it and breathing with story time (deterministic)."""
    import numpy as np
    H, W = x.shape[:2]
    xs, ys = _grid(H, W)
    tsec = w / max(fps, 1)
    along = 0.5 + 0.32 * math.sin(2 * math.pi * tsec / 7.0 + 0.6) + 0.08 * math.sin(2 * math.pi * tsec / 2.3)
    breathe = 0.85 + 0.15 * math.sin(2 * math.pi * tsec / 3.1 + 1.3)
    if edge in ("left", "right"):
        px, py, span = (-0.12 * W if edge == "left" else 1.12 * W), along * H, H
    else:
        px, py, span = along * W, (-0.12 * H if edge == "top" else 1.12 * H), W
    d2 = ((xs - px) ** 2 + (ys - py) ** 2) / (span * 0.55 * breathe) ** 2
    glow = np.exp(-d2)[..., None] * np.array([1.0, 0.45, 0.12]) + np.exp(-d2 * 3.5)[..., None] * np.array([0.35, 0.35, 0.15])
    leak = np.clip(glow * a * 1.6, 0, 1)
    return 1 - (1 - x) * (1 - leak)  # screen: light adds, never darkens


def vignette(x, a):
    import numpy as np
    H, W = x.shape[:2]
    xs, ys = _grid(H, W)
    r = np.sqrt(((xs - (W - 1) / 2) / (W / 2)) ** 2 + ((ys - (H - 1) / 2) / (H / 2)) ** 2) / math.sqrt(2)
    t = np.clip((r - 0.25) / 0.75, 0, 1)
    return x * (1 - 0.9 * a * t * t * (3 - 2 * t))[..., None]


def grain(x, a, w, t):
    """Monochrome grain, strongest in the mid-tones; seeded by the story frame and the track frame."""
    import numpy as np
    H, W = x.shape[:2]
    rng = np.random.default_rng([int(round(w * 1000)) % (2 ** 32), int(t) % (2 ** 32), 1729])
    n = rng.standard_normal((H, W))
    n = _blur(np.repeat(((n * 0.18) + 0.5)[..., None], 3, axis=2), 0.55)[..., 0] - 0.5  # clump it a little, like film
    n /= max(float(n.std()), 1e-6)
    L = _lum(x)
    k = (0.45 + 2.2 * L * (1 - L)) * 0.075 * a
    return np.clip(x + (n * k)[..., None], 0, 1)


def grade_array(x, e, w=0.0, t=0, fps=24):
    """One grade entry on a float RGB array (H×W×3, 0..1)."""
    if e.get("fisheye"):
        x = fisheye(x, e["fisheye"])
    if e.get("tilt_shift"):
        x = tilt_shift(x, e["tilt_shift"], e.get("focus_y") or 0.55, e.get("focus_h") or 0.2)
    if e.get("aberration"):
        x = aberration(x, e["aberration"])
    if e.get("look"):
        x = look(x, e["look"], 1.0 if e.get("amount") is None else e["amount"], e.get("colors"))
    if e.get("saturation"):
        import numpy as np
        x = np.clip(_sat(x, e["saturation"]), 0, 1)
    if e.get("light_leak"):
        x = light_leak(x, e["light_leak"], e.get("leak_edge") or "left", w, fps)
    if e.get("vignette"):
        x = vignette(x, e["vignette"])
    if e.get("grain"):
        x = grain(x, e["grain"], w, t)
    return x


def active(entries, w):
    return [e for e in entries or [] if e["w0"] - 1e-6 <= w < e["w1"] - 1e-6]


def compose(im, entries, f, fps=24):
    """The finished frame `im` (PIL RGB) graded by every entry of the segment whose range holds story frame f["w"]."""
    import numpy as np
    from PIL import Image
    on = active(entries, f["w"])
    if not on:
        return im
    x = np.asarray(im.convert("RGB"), dtype=np.float64) / 255
    for e in on:
        x = grade_array(x, e, f["w"], f.get("t", 0), fps)
    return Image.fromarray(np.clip(x * 255 + 0.5, 0, 255).astype(np.uint8))
