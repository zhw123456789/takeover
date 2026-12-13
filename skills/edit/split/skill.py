"""split (corner tags from tools/demo_stack.py, two-up idea from projects/xfmt compose_pair / tools/stack_compose.py): for a
window of the cut, two CAMERA views share the screen — left|right, top/bottom, or picture-in-picture — on exactly the same
story frame, each with a small corner label. Never more than two panels; never a map / overhead layout model. Outside the
window the cut stays a normal single picture, so a film can go single → two-up → single as often as it likes (one split
entry per window).

Inside a window the panels can change: "shots": [["A", "B"], ["C", "B"]] + "switch": ["event:x"] = A|B until event x,
then C|B. Going in and out of the window: a hard cut, or a short push (4–6 frames) where the main picture shrinks from
full frame into its panel while the second slides in (and the reverse on the way out).

Same story frame: each second panel is copied as <B>__S<n>s<k> with the main panel's start frame and time skills, so both
time maps are identical and every screen frame of both panels samples the same story frame. Main shots are unchanged."""
import math

VERSION = "0.2"
SUMMARY = "two camera views side by side / stacked / picture-in-picture for a window, same story frame, max 2 panels"
LAYOUTS = ("lr", "tb", "pip")
MAP_WORDS = ("map", "model", "minimap", "plan", "tabletop", "沙盘", "地图", "平面图", "走位图")
PARAMS = {
    "from": {"type": "time", "required": True, "help": "where the window starts (single picture before it)"},
    "to": {"type": "time", "required": True, "help": "where it ends (single picture again after it)"},
    "shots": {"type": "list", "required": True,
              "help": "[main, second] camera shots, or phases [[A, B], [C, B], ...] that change at 'switch'; main = left / top / the big picture"},
    "switch": {"type": "list", "default": None, "help": "times where the next phase starts (one fewer than phases); default evenly spaced"},
    "layout": {"type": "choice", "choices": list(LAYOUTS), "default": "lr", "help": "lr = left|right, tb = top/bottom, pip = picture-in-picture"},
    "labels": {"type": "list", "default": None,
               "help": "corner labels: [\"POLICE CAR\", \"HELICOPTER\"] for every phase, or one pair per phase; default the shot ids"},
    "transition": {"type": "choice", "choices": ["slide", "cut"], "default": "slide",
                   "help": "in/out of the window: slide = the main picture shrinks into its panel over a few frames; cut = hard cut"},
    "transition_frames": {"type": "number", "min": 4, "max": 6, "default": 5, "help": "frames of the slide in and out"},
    "pip_corner": {"type": "choice", "choices": ["tr", "tl", "br", "bl"], "default": "br", "help": "pip: corner of the small picture"},
    "pip_scale": {"type": "number", "min": 0.2, "max": 0.5, "default": 0.33, "help": "pip: width of the small picture as a fraction of the frame"},
}
EXAMPLE = {"style": "split", "from": "event:near_miss_truck-1s", "to": "event:near_miss_truck+1s",
           "shots": [["R1_police_hood", "M01_drone"], ["near_miss_truck_3_react", "M01_drone"]], "switch": ["event:near_miss_truck"],
           "layout": "lr", "labels": [["POLICE CAR", "HELICOPTER"], ["DRIVER", "HELICOPTER"]]}


def phases(a):
    sh = a["shots"]
    return [list(sh)] if sh and all(isinstance(s, str) for s in sh) else [list(p) for p in sh]


def map_like(spec, frames=None):
    """A layout map / tabletop model / top-down plan is not a camera: name words, see-through roof, a straight-down view."""
    text = " ".join(str(spec.get(k, "")) for k in ("id", "beat", "role")).lower()
    if any(w in text for w in MAP_WORDS):
        return "its name says it is a map / model"
    if spec.get("see_through") or spec.get("map") or spec.get("model"):
        return "it is a see-through overhead (map) view"
    if frames:
        pit = []
        for f in frames:
            d = [f["look"][i] - f["cam"][i] for i in range(3)]
            pit.append(math.degrees(math.asin(max(-1.0, min(1.0, -d[1] / (math.hypot(*d) or 1e-9))))))
        pit.sort()
        if pit[len(pit) // 2] > 80:
            return f"it looks straight down ({pit[len(pit) // 2]:.0f}°) like a map"
    return None


def validate(a, world, pdir):
    import json
    from core.styles import StyleError
    sh = a["shots"]
    ok = isinstance(sh, list) and sh and (all(isinstance(s, str) for s in sh) or all(isinstance(p, list) for p in sh))
    if not ok:
        raise StyleError(f"split: 'shots' must be [main, second] or a list of such pairs, got {sh!r}")
    ph = phases(a)
    have = {p.stem for p in (pdir / "shots").glob("*.json")}
    for p in ph:
        if len(p) != 2 or not all(isinstance(s, str) for s in p):
            raise StyleError(f"split: every phase must be exactly two shot ids [main, second] (never more than two panels), got {p!r}")
        if p[0] == p[1]:
            raise StyleError(f"split: the two panels must be different shots, got {p!r}")
        for s in p:
            if s not in have:
                raise StyleError(f"split: shot {s!r} is not in shots/; pick from: {', '.join(sorted(x for x in have if not x.startswith('S') and '__S' not in x)[:30])}")
            why = map_like(json.loads((pdir / "shots" / f"{s}.json").read_text()))
            if why:
                raise StyleError(f"split: {s} cannot be a panel because {why}; both panels must be camera shots")
    sw = a["switch"]
    if sw is not None and len(sw) != len(ph) - 1:
        raise StyleError(f"split: 'switch' needs {len(ph) - 1} time(s) for {len(ph)} phases, got {len(sw)}")
    w0, w1 = world.t(a["from"]), world.t(a["to"])
    if w1 - w0 < 6:
        raise StyleError("split: 'to' must come at least 6 frames after 'from'")
    if sw:
        ts = [world.t(x) for x in sw]
        if not all(w0 + 3 <= t <= w1 - 3 for t in ts) or ts != sorted(ts):
            raise StyleError(f"split: 'switch' times must be in order and inside the window (story f{w0:.0f}–f{w1:.0f})")
    lab = a["labels"]
    if lab is not None:
        flat = len(lab) == 2 and all(isinstance(x, str) for x in lab)
        if not flat and not (len(lab) == len(ph) and all(isinstance(x, list) and len(x) == 2 for x in lab)):
            raise StyleError("split: 'labels' must be two short texts, or one pair per phase")


def expand(a, C):
    ph = phases(a)
    w0, w1 = C.t(a["from"]), C.t(a["to"])
    cuts = [C.t(x) for x in a["switch"]] if a["switch"] else [w0 + (w1 - w0) * k / len(ph) for k in range(1, len(ph))]
    bounds = [w0] + cuts + [w1]
    lab = a["labels"]
    labs = [lab] * len(ph) if lab and all(isinstance(x, str) for x in lab) else (lab or [p[:] for p in ph])
    segs = []
    for k, (A, B) in enumerate(ph):
        a0, a1 = bounds[k], bounds[k + 1]
        for s in (A, B):
            r0, r1 = C.rep(s)["story"]
            if r0 > a0 + 0.5 or r1 < a1 - 0.5:
                raise ValueError(f"split: shot {s} covers story f{r0:.0f}–f{r1:.0f}, not phase {k + 1} f{a0:.0f}–f{a1:.0f}; "
                                 f"move from/to/switch or pick a shot that covers it")
        sa, sb = C.spec(A), C.spec(B)
        nb = f"{B}__S{C.index}s{k + 1}"
        # same start + same time skills as A → identical time maps (a time map is integrated forward from its start)
        C.write_shot({**sb, "id": nb, "range": [C.rep(A)["story"][0], C.rep(B)["story"][1]], "time": sa.get("time", []),
                      "style": "split", "style_of": B, "generated": False})
        tr = a["transition"] if a["transition"] == "slide" else None
        segs.append({"shot": A, "in": round(a0, 3), "out": round(a1, 3), "style": "split",
                     "why": f"two-up {k + 1}/{len(ph)}: {labs[k][0]} | {labs[k][1]}, same story frame",
                     "split": {"shots": [A, nb], "layout": a["layout"], "labels": labs[k], "pip_corner": a["pip_corner"],
                               "pip_scale": a["pip_scale"], "by": C.index, "phase": k + 1,
                               "enter": tr if k == 0 else None, "exit": tr if k == len(ph) - 1 else None,
                               "tf": int(a["transition_frames"])}})
    C.splice(w0, w1, segs)


def checks(a, C, timeline):
    from skills.camera.path.skill import clearance
    rows = []
    mine = [s for s in timeline if s.get("split") and s["split"].get("by") == C.index]
    if not mine:
        return [("✗", "the split window is not in the cut (a later style re-cut this stretch?)")]
    over = [s for s in timeline if s.get("split") and len(s["split"]["shots"]) > 2]
    rows.append(("✓" if not over else "✗", "at most 2 panels on screen at any time" if not over else f"{len(over)} segments have more than 2 panels"))
    w0, w1 = C.t(a["from"]), C.t(a["to"])
    i0 = timeline.index(mine[0])
    i1 = timeline.index(mine[-1])
    before = timeline[i0 - 1] if i0 else None
    after = timeline[i1 + 1] if i1 + 1 < len(timeline) else None
    single = lambda s: s is None or not s.get("split")  # noqa: E731
    rows.append(("✓" if single(before) and single(after) else "ℹ",
                 f"single picture → two-up at {mine[0]['start_s']:.2f} s ({a['transition']}"
                 + (f" {a['transition_frames']} frames" if a["transition"] == "slide" else "") + f") → single picture at "
                 f"{mine[-1]['start_s'] + mine[-1]['screen_s']:.2f} s" if single(before) and single(after)
                 else "this window touches another split window (no single picture between them)"))
    for s in mine:
        A, B = s["split"]["shots"]
        fa = [f for f in C.track(A) if s["in"] <= f["w"] < s["out"]]
        fb = [f for f in C.track(B) if s["in"] <= f["w"] < s["out"]]
        same = len(fa) == len(fb) and all(abs(x["w"] - y["w"]) < 1e-6 for x, y in zip(fa, fb))
        rows.append(("✓" if same else "✗", f"phase {s['split']['phase']} {A} | {B}: {len(fa)} screen frames, story frames identical in both panels"
                     if same else f"phase {s['split']['phase']} {A} | {B}: story frames differ ({len(fa)} vs {len(fb)} frames) → apply again"))
        for sid, fr in ((A, fa), (B, fb)):
            why = map_like(C.spec(sid), fr)
            if why:
                rows.append(("✗", f"{sid} is not a camera panel: {why} → use a camera shot"))
        win = fb[::2]
        cl = min(clearance(C.world, win), key=lambda c: c["min"]) if win else None
        if cl and cl["min"] < 0.12:  # only what is on screen counts: the re-timed panel may hit a wall outside the window
            rows.append(("✗", f"{B} (second panel) comes within {cl['min']:.2f} m of {cl['min_what']} while on screen → pick another second shot"))
    return rows


# ---- compositing (preview / sample) --------------------------------------------------------------------------------
def _rects(sp, W, H):
    """(main, second) panel boxes [x, y, w, h] for the final layout and for the start of a slide (p = 0)."""
    lay = sp["layout"]
    if lay == "lr":
        gap = 8
        pw = (W - gap) // 2
        ph = round(pw * 9 / 16)
        y = (H - ph) // 2
        end = ([0, y, pw, ph], [pw + gap, y, pw, ph])
        start = ([0, 0, W, H], [W, y, pw, ph])
    elif lay == "tb":
        gap = 8
        ph = (H - gap) // 2
        pw = round(ph * 16 / 9)
        x = (W - pw) // 2
        end = ([x, 0, pw, ph], [x, ph + gap, pw, ph])
        start = ([0, 0, W, H], [x, H, pw, ph])
    else:
        pw = round(W * sp.get("pip_scale", 0.33))
        ph = round(pw * 9 / 16)
        m, c = 18, sp.get("pip_corner", "br")
        x = W - pw - m if c[1] == "r" else m
        y = H - ph - m if c[0] == "b" else m
        end = ([0, 0, W, H], [x, y, pw, ph])
        start = ([0, 0, W, H], [W if c[1] == "r" else -pw, y, pw, ph])
    return end, start


def progress(sp, k, n):
    """0 = single picture, 1 = full two-up, for screen frame k of n inside this segment."""
    tf = sp.get("tf", 5)
    p = 1.0
    if sp.get("enter") == "slide" and k < tf:
        p = min(p, (k + 1) / (tf + 1))
    if sp.get("exit") == "slide" and k >= n - tf:
        p = min(p, (n - k) / (tf + 1))
    return p * p * (3 - 2 * p)


def compose(a_img, b_img, sp, size=(1280, 720), k=None, n=None):
    """One screen frame of a split segment on a 16:9 canvas. k / n (frame index / length of the segment) drive the slide."""
    from PIL import Image, ImageDraw
    from tools.demo_stack import tag
    W, H = size
    p = progress(sp, k, n) if k is not None and n else 1.0
    (ea, eb), (sa, sb) = _rects(sp, W, H)
    ra = [round(s + (e - s) * p) for s, e in zip(sa, ea)]
    rb = [round(s + (e - s) * p) for s, e in zip(sb, eb)]
    img = Image.new("RGB", (W, H), (0, 0, 0))
    img.paste(a_img.convert("RGB").resize((max(1, ra[2]), max(1, ra[3]))), (ra[0], ra[1]))
    if sp["layout"] == "pip":
        d = ImageDraw.Draw(img)
        d.rectangle([rb[0] - 3, rb[1] - 3, rb[0] + rb[2] + 2, rb[1] + rb[3] + 2], fill=(240, 240, 240))
    img.paste(b_img.convert("RGB").resize((max(1, rb[2]), max(1, rb[3]))), (rb[0], rb[1]))
    if p >= 0.999:
        d = ImageDraw.Draw(img)
        la, lb = sp.get("labels") or ["", ""]
        small = 14 if sp["layout"] == "pip" else 18
        tag(d, (ra[0] + 14, ra[1] + 12), la, 18)
        tag(d, (rb[0] + 10, rb[1] + 10), lb, small, fg=(255, 255, 255), bg=(20, 20, 20))
    return img
