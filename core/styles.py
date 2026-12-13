"""Edit styles: named editing devices a director picks from a menu (skills/edit/<style>/: SKILL.md + skill.py).

projects/<p>/style.json = {"styles": [{"style": "bullet_time", "at": "event:x7_contact", ...}, ...]}

apply(pdir): start from the base cut (edit_base.json: a snapshot of the edit.json that was there before any style, or a
fresh rough cut when cut_on_action is chosen), then every style in list order writes its own shots (shots/S<n>_*.json,
carrying a "style" key, compiled with the normal checks) and splices its segments into the cut. Result: edit.json with
"from_styles": true. Later styles work on the result of earlier ones.
Without style.json nothing here runs, so existing projects cut and render exactly as before.

Times in style parameters: a story frame number, or "event:<id>", "event:<id>+12" (frames), "event:<id>-0.5s" (seconds).
(Exception: the `points` / `aims` tables of oner go straight to the path camera skill, where plain numbers are seconds.)"""
import importlib.util
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SK = ROOT / "skills" / "edit"
ORDER = ["cut_on_action", "pace_curve", "scale_ladder", "cross_cut", "event_sync_cut", "match_cut", "smash_cut", "pov_cut",
         "reaction_insert", "whip_transition", "linger", "cctv_jump", "oner", "split", "bullet_time", "speed_ramp", "dutch",
         "letterbox", "transition", "grade"]  # menu order = a sensible list order (grammar first, effects and finishing last)


class StyleError(ValueError):
    """A plain-language problem with a style request: what is wrong and how to fix it."""


def module(name):
    f = SK / name / "skill.py"
    if not f.exists():
        raise StyleError(f"there is no edit style called {name!r}; pick one of: {', '.join(names())}")
    spec = importlib.util.spec_from_file_location(f"edit_style_{name}", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def names():
    have = {p.parent.name for p in SK.glob("*/skill.py")}
    return [n for n in ORDER if n in have] + sorted(have - set(ORDER))


# ---- parameter validation ------------------------------------------------------------------------------------------
def _is_time(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return True
    return isinstance(v, str) and v.startswith("event:")


def _check_time(world, name, key, v):
    if not _is_time(v):
        raise StyleError(f"{name}: '{key}' must be a story frame number or \"event:<id>\" (optionally +12 frames or -0.5s), "
                         f"got {json.dumps(v)}")
    if isinstance(v, str):
        eid = v[6:].split("+")[0].split("-")[0]
        ids = [e["id"] for e in world.d["events"]]
        if eid not in ids:
            raise StyleError(f"{name}: '{key}' points at event {eid!r}, which this project does not have; "
                             f"events here: {', '.join(ids)}")
    w = world.t(v)
    if not 0 <= w <= world.d["frames"] - 1:
        raise StyleError(f"{name}: '{key}' = {json.dumps(v)} is story frame {w:.1f}, outside the story (0–{world.d['frames'] - 1})")
    return w


def validate(pdir, req):
    """req: one style request {"style": name, ...params}. Returns the request with defaults filled in.
    Raises StyleError with one plain sentence on the first problem."""
    from core.world import World
    if not isinstance(req, dict) or "style" not in req:
        raise StyleError('each style must be an object with a "style" key, e.g. {"style": "bullet_time", "at": "event:x7_contact"}')
    name = req["style"]
    m = module(name)
    P = m.PARAMS
    extra = [k for k in req if k != "style" and k not in P]
    if extra:
        raise StyleError(f"{name}: unknown parameter {extra[0]!r}; allowed: {', '.join(P)}")
    world = World.load(Path(pdir) / "world.json")
    shots = {p.stem for p in (Path(pdir) / "shots").glob("*.json")}
    out = {"style": name}
    for k, spec in P.items():
        if k not in req:
            if spec.get("required"):
                raise StyleError(f"{name}: '{k}' is required ({spec['help']}); example: {json.dumps(m.EXAMPLE)}")
            out[k] = spec.get("default")
            continue
        v, ty = req[k], spec["type"]
        if v is None and not spec.get("required"):
            out[k] = None
            continue
        if ty == "event":
            if not (isinstance(v, str) and v.startswith("event:")):
                ids = [e["id"] for e in world.d["events"]]
                raise StyleError(f"{name}: '{k}' must name a story event like \"event:{ids[-1]}\" (events here: {', '.join(ids)}), got {json.dumps(v)}")
            _check_time(world, name, k, v)
        elif ty == "time":
            _check_time(world, name, k, v)
        elif ty == "range":
            if not (isinstance(v, list) and len(v) == 2):
                raise StyleError(f"{name}: '{k}' must be [start, end] (frames or event refs), got {json.dumps(v)}")
            a, b = (_check_time(world, name, k, x) for x in v)
            if b - a < 6:
                raise StyleError(f"{name}: '{k}' must run forward and last at least 6 frames; {json.dumps(v)} is story f{a:.0f}–f{b:.0f}")
        elif ty == "number":
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise StyleError(f"{name}: '{k}' must be a number ({spec['help']}), got {json.dumps(v)}")
            lo, hi = spec.get("min", -math.inf), spec.get("max", math.inf)
            if not lo <= v <= hi:
                raise StyleError(f"{name}: '{k}' = {v} is out of range; use a value from {lo} to {hi} ({spec['help']})")
        elif ty == "choice":
            if v not in spec["choices"]:
                raise StyleError(f"{name}: '{k}' must be one of {', '.join(map(str, spec['choices']))}, got {json.dumps(v)}")
        elif ty == "shot":
            if v not in shots:
                raise StyleError(f"{name}: '{k}' names shot {v!r}, which is not in shots/; "
                                 f"pick one of: {', '.join(sorted(s for s in shots if not s.startswith('S') and '__S' not in s)[:30])}")
        elif ty == "bool":
            if not isinstance(v, bool):
                raise StyleError(f"{name}: '{k}' must be true or false, got {json.dumps(v)}")
        elif ty == "list":
            if not isinstance(v, list):
                raise StyleError(f"{name}: '{k}' must be a list ({spec['help']}), got {json.dumps(v)}")
        elif ty == "string":
            if not isinstance(v, str):
                raise StyleError(f"{name}: '{k}' must be text, got {json.dumps(v)}")
        elif ty == "any":
            pass
        out[k] = v
    if hasattr(m, "validate"):
        m.validate(out, world, Path(pdir))  # style-specific cross-checks (raise StyleError)
    return out


# ---- the working state a style edits ---------------------------------------------------------------------------------
class Cut:
    """What a style sees: the project, its world, its shots, and the cut it splices into."""

    def __init__(self, pdir, segs, target_asl):
        from core.world import World
        self.pdir = Path(pdir)
        self.world = World.load(self.pdir / "world.json")
        self.W = self.world.d
        self.fps = self.W["fps"]
        self.end = self.W["frames"] - 1.0
        self.segs = [dict(s) for s in segs]
        self.target_asl = target_asl
        self.index = 0  # position of the style being applied (1-based), for shot ids
        self.made = []  # shot ids written by styles in this apply
        self.notes = []

    def t(self, ref):
        return float(self.world.t(ref))

    def spec(self, sid):
        return json.loads((self.pdir / "shots" / f"{sid}.json").read_text())

    def rep(self, sid):
        return json.loads((self.pdir / "out" / sid / "report.json").read_text())

    def track(self, sid):
        return json.loads((self.pdir / "out" / sid / "track.json").read_text())["frames"]

    def covers(self, sid, a, b):
        r = self.rep(sid)["story"]
        return r[0] <= a + 0.5 and r[1] >= b - 0.5

    def seg_at(self, w):
        """index of the segment showing story frame w"""
        for i, s in enumerate(self.segs):
            if s["in"] <= w < s["out"]:
                return i
        return len(self.segs) - 1 if self.segs and w >= self.segs[-1]["out"] else 0

    def write_shot(self, spec):
        """Write shots/<id>.json (marked with the style) and compile it with the normal checks."""
        from core.compile import compile_shot
        spec = {"generated": False, **spec}
        p = self.pdir / "shots" / f"{spec['id']}.json"
        p.write_text(json.dumps(spec, ensure_ascii=False, indent=1))
        rep, _ = compile_shot(p)
        self.made.append(spec["id"])
        return rep

    def variant(self, sid, tag, time=None, style=None, drop_time_at=None, fx=None, **extra):
        """A copy of shot sid with extra time skills (slow motion) — the original shot file is never touched.
        drop_time_at: story frame; existing slow_mo entries centred there are replaced instead of stacked."""
        s = self.spec(sid)
        base = s.get("style_of", sid) if s.get("style") else sid
        keep = []
        for t in s.get("time", []):
            at = t.get("args", {}).get("at")
            if drop_time_at is not None and at is not None and abs(self.t(at) - drop_time_at) < 1.0:
                continue
            keep.append(t)
        nid = f"{base}__S{self.index}{tag}"
        new = {**s, "id": nid, "time": keep + list(time or []), "style": style or "variant", "style_of": base, "generated": False, **extra}
        if fx:  # camera moves layered on top (core/camfx.py: whip, roll, crash_zoom)
            new["fx"] = list(s.get("fx", [])) + list(fx)
        self.write_shot(new)
        return nid

    def splice(self, a, b, new):
        """Replace story [a, b) of the cut with `new` segments (which must tile [a, b)); neighbours are trimmed."""
        out = []
        for s in self.segs:
            if s["out"] <= a + 1e-6 or s["in"] >= b - 1e-6:
                out.append(s)
                continue
            if s["in"] < a - 1e-6:
                out.append({**s, "out": a})
            if s["out"] > b + 1e-6:
                out.append({**s, "in": b})
        out = [s for s in out if s["out"] - s["in"] > 0.5]
        new = [dict(s) for s in new]
        if new:  # a remnant of a few frames left beside the new segments is a flash cut: give those frames to the new segment
            for s in list(out):
                short = s["out"] - s["in"] < 6
                if short and abs(s["in"] - b) < 1e-6 and self.covers(new[-1]["shot"], new[-1]["in"], s["out"]):
                    new[-1]["out"] = s["out"]
                    out.remove(s)
                elif short and abs(s["out"] - a) < 1e-6 and self.covers(new[0]["shot"], s["in"], new[0]["out"]):
                    new[0]["in"] = s["in"]
                    out.remove(s)
        out += new
        out.sort(key=lambda s: s["in"])
        # tidy: contiguous, no slivers
        clean = []
        for s in out:
            if clean and abs(s["in"] - clean[-1]["out"]) > 1e-6:
                s["in"] = clean[-1]["out"]
            if clean and s["out"] - s["in"] < 0.5:
                clean[-1]["out"] = s["out"]
                continue
            clean.append(s)
        self.segs = clean

    def pair_centre(self, w):
        """Ground point between the axis subjects (figures' pelvis / vehicles' centre) at story frame w."""
        st = self.world.state_at(w)
        pts = [st["points"][s].get("pelvis") or st["points"][s].get("centre") for s in self.world.axis if s in st["points"]]
        pts = [p for p in pts if p] or [(0.0, 1.0, 0.0)]
        return tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))


def load_styles(pdir):
    f = Path(pdir) / "style.json"
    if not f.exists():
        return []
    d = json.loads(f.read_text())
    return d.get("styles", []) if isinstance(d, dict) else d


def apply(pdir, reqs=None):
    """Expand style.json (or the given requests) into shots + edit.json. Returns (Cut, validated requests, rows)."""
    from tools.edit import cut as rough_cut
    pdir = Path(pdir)
    reqs = [validate(pdir, r) for r in (load_styles(pdir) if reqs is None else reqs)]
    bf, ef = pdir / "edit_base.json", pdir / "edit.json"
    coa = [r for r in reqs if r["style"] == "cut_on_action"]
    if not bf.exists():  # snapshot of the cut before any style (restored by `director.py style <p> --reset`)
        if ef.exists() and not json.loads(ef.read_text()).get("from_styles"):
            bf.write_text(ef.read_text())
        else:
            rough_cut(pdir, force=True, out=bf)
    if coa:  # cut_on_action defines the base cut, wherever it is in the list
        base = rough_cut(pdir, force=True, pace=coa[0].get("pace"), pre=coa[0].get("pre_frames"), out=pdir / "edit_cut_on_action.json")
    else:
        base = json.loads(bf.read_text())
    C = Cut(pdir, base["segments"], base.get("target_asl", 1.6))
    rows = []
    for i, r in enumerate(reqs, 1):
        C.index = i
        m = module(r["style"])
        n0 = len(C.made)
        m.expand(r, C)
        rows.append(("ℹ", f"style {i} {r['style']}: wrote {C.made[n0:] or 'no new shots'}"))
    merged = []  # neighbouring segments of the same shot play as one (no cut between them)
    for sg in C.segs:
        if merged and merged[-1]["shot"] == sg["shot"] and not (sg.get("split") or sg.get("hud") or merged[-1].get("split") or merged[-1].get("hud")) \
                and sg.get("letterbox") == merged[-1].get("letterbox"):  # a letterbox that starts mid-shot keeps its own piece
            merged[-1]["out"] = sg["out"]
            if sg.get("transitions"):  # marks of a transition (skills/edit/transition) travel with the merged segment
                have = {(t["by"], t["side"]) for t in merged[-1].get("transitions", [])}
                merged[-1]["transitions"] = merged[-1].get("transitions", []) + [t for t in sg["transitions"] if (t["by"], t["side"]) not in have]
        else:
            merged.append(sg)
    C.segs = merged
    for name in dict.fromkeys(r["style"] for r in reqs):  # styles that finish on the final cut (transition: lined-up copies; grade: marks)
        m = module(name)
        if hasattr(m, "finalize"):
            m.finalize(C)
    ed = {"generated": False, "from_styles": True, "target_asl": C.target_asl, "styles": reqs, "segments": C.segs}
    ef.write_text(json.dumps(ed, ensure_ascii=False, indent=1))
    return C, reqs, rows


def check(pdir, reqs=None):
    """The edit checks (tools/edit.py check) + every style's own checks. Returns rows."""
    from tools.edit import check as edit_check
    pdir = Path(pdir)
    ed = json.loads((pdir / "edit.json").read_text())
    reqs = [validate(pdir, r) for r in (reqs if reqs is not None else ed.get("styles", []))]  # fills defaults added since
    rows, timeline = edit_check(pdir)
    C = Cut(pdir, ed["segments"], ed.get("target_asl", 1.6))
    out = list(rows)
    for i, r in enumerate(reqs, 1):
        C.index = i
        m = module(r["style"])
        for s, msg in m.checks(r, C, timeline):
            out.append((s, f"[{r['style']}] {msg}"))
    out += grammar(C, timeline, rows)
    return out, timeline


def grammar(C, timeline, edit_rows=()):
    """Film-grammar read of the finished cut. Advice only: ✓ / ⚠ / ℹ, never ✗."""
    rows = []
    T = [s for s in timeline if s["screen_s"] > 0]
    if len(T) < 3:
        return [("ℹ", "[grammar] fewer than 3 cuts: nothing to read")]
    L = [s["screen_s"] for s in T]
    mean = sum(L) / len(L)
    cv = (sum((x - mean) ** 2 for x in L) / len(L)) ** 0.5 / mean
    n = len(L)
    xs = [sum(L[:i]) for i in range(n)]
    mx = sum(xs) / n
    slope = sum((x - mx) * (y - mean) for x, y in zip(xs, L)) / (sum((x - mx) ** 2 for x in xs) or 1)
    trend = "getting shorter" if slope < -0.02 else "getting longer" if slope > 0.02 else "flat"
    rows.append(("✓" if cv >= 0.35 else "⚠", f"[grammar] rhythm: shot lengths vary {cv:.2f} (std/mean; < 0.35 feels metronomic), "
                 f"{min(L):.2f}–{max(L):.2f} s, trend {trend}" + ("" if cv >= 0.35 else " → try pace_curve")))
    sizes = []
    for s in T:
        sizes.append(shot_scale(C, s["shot"], (s["in"] + s["out"]) / 2)[0])
    same = [f"{a['shot']}→{b['shot']}" for a, b, x, y in zip(T, T[1:], sizes, sizes[1:])
            if x == y and a["shot"] != b["shot"] and not (a.get("style") == b.get("style") == "cctv_jump") and not a.get("split")]
    rows.append(("✓" if len(same) <= max(1, 0.25 * (n - 1)) else "⚠", f"[grammar] shot size: {n - 1 - len(same)}/{n - 1} cuts change size "
                 f"({', '.join(sizes[:12])}{'…' if n > 12 else ''})" + (f"; same size: {same[:4]} → try scale_ladder" if same else "")))
    acts = [e["f"] for e in C.W["events"] if e.get("kind") in ("contact", "windup", "turn", "start", "light", "light_out", "impact", "land", "throw", "clash", "grab", "fall")]
    on = sum(1 for s in T[1:] if any(-8 <= e - s["in"] <= 8 for e in acts))
    rows.append(("✓" if on >= 0.3 * (n - 1) else "⚠", f"[grammar] cutting on action: {on}/{n - 1} cuts within 8 frames of an action event"))
    keys = [e for e in C.W["events"] if e.get("kind") == "contact" and e.get("subject")]
    miss = []
    for e in keys:
        after = [s for s in T if e["f"] <= s["in"] <= e["f"] + 1.5 * C.fps]
        roles = {s.get("role") for s in after} | {s.get("style") for s in after}
        if not roles & {"reaction", "reaction_insert", "pov_cut"}:
            miss.append(e["id"])
    rows.append(("✓" if not miss else "⚠", f"[grammar] reactions: {len(keys) - len(miss)}/{len(keys)} key events get a reaction cut within 1.5 s"
                 + (f"; none after {miss[:5]} → reaction_insert" if miss else "")))
    gap = worst = 0.0
    for s in T:
        if s["role"] in ("anchor", "orientation"):
            gap = 0.0
        else:
            gap += s["screen_s"]
            worst = max(worst, gap)
    nw = sum(1 for s in T if s["role"] in ("anchor", "orientation"))
    rows.append(("✓" if worst <= 8 else "⚠", f"[grammar] geography: {nw} wide/anchor cuts, longest stretch without one {worst:.1f} s"))
    cross = [m for st, m in edit_rows if "crosses the line" in m]
    rows.append(("✓" if not cross else "⚠", f"[grammar] axis: {len(cross)} line crossing(s)" + (f": {cross[0][18:80]}" if cross else "")))
    from core.lighting import cut_rows  # shot lamps (core/lighting.py): nothing when no shot is lit
    rows += cut_rows(C, timeline)
    return rows


def view_dir(frames, w):
    fr = min(frames, key=lambda f: abs(f["w"] - w))
    return [fr["look"][i] - fr["cam"][i] for i in range(3)], fr


def angle_between(a, b):
    c = sum(x * y for x, y in zip(a, b)) / (math.hypot(*a) * math.hypot(*b) or 1e-9)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


# ---- shared film-grammar helpers (edit styles + the grammar checks) ---------------------------------------------------
SCALES = ("wide", "medium", "close")


def scale_of(fr):
    """Shot size from the lens and the distance to what the camera looks at: focal (mm) / distance (m).
    < 7 wide (whole bodies / cars in their street), < 16 medium (waist up, one car), else close (a face, a wheel)."""
    k = fr["focal"] / max(math.dist(fr["cam"], fr["look"]), 0.3)
    return ("wide" if k < 7 else "medium" if k < 16 else "close"), k


def frame_at(frames, w):
    return min(frames, key=lambda f: abs(f["w"] - w))


def screen_pos(C, sid, w, subject):
    """Where `subject` sits on screen in shot sid at story frame w: (x, y) in -1..1, or None if behind the camera."""
    from core.framing import project
    from core.subjects import subject_point
    fr = frame_at(C.track(sid), w)
    p = project(fr["cam"], fr["look"], fr["focal"], subject_point(C.world, C.world.state_at(fr["w"]), subject))
    return (p[0], p[1]) if p else None


def subjects_of(C, sid):
    """Which cast / vehicles a shot is about (its subject / who / pair args, else ids named in its beat)."""
    sp = C.spec(sid)
    a = sp.get("args", {})
    out = [a[k] for k in ("subject", "who") if isinstance(a.get(k), str)]
    for k in ("pair", "subjects"):
        if isinstance(a.get(k), list):
            out += [x for x in a[k] if isinstance(x, str)]
    if not out:
        txt = f"{sp.get('id', '')} {sp.get('beat', '')}"
        out = [s for s in list(C.world.figures) + list(C.world.vehicles or []) if s in txt]
    return out


def covering(C, a, b, styled=False):
    """Shot ids (not written by a style, unless styled=True) whose story range covers [a, b]."""
    from tools.edit import load
    return [sid for sid, sh in load(C.pdir, skip_styled=not styled).items()
            if sh["rep"]["story"][0] <= a + 0.5 and sh["rep"]["story"][1] >= b - 0.5]


def key_events(world, kinds=("contact", "turn", "light_out", "light", "impact", "land", "fall", "throw", "clash", "grab")):
    return [e for e in world.d["events"] if e.get("kind") in kinds]


def shot_scale(C, sid, w):
    """Shot size of sid at story frame w, measured on what the shot is about: its subject (or the nearest axis subject):
    focal (mm) / distance to it (m) → wide / medium / close (same bands as scale_of). Windscreen / rear mounts that look
    down the road count as medium."""
    from core.subjects import subject_point
    sp = C.spec(sid)
    if sp.get("skill") == "mount" and sp.get("args", {}).get("preset") in ("hood", "rear"):
        return "medium", 10.0
    fr = frame_at(C.track(sid), w)
    st = C.world.state_at(fr["w"])
    cast = set(C.world.figures) | set(C.world.vehicles or [])
    subs = [s for s in subjects_of(C, sid) if s in cast] or [s for s in C.world.axis if s in st["points"]]
    if not subs:
        return scale_of(fr)
    pts = [subject_point(C.world, st, s) for s in subs]
    d = min(math.dist(fr["cam"], p) for p in pts)
    k = fr["focal"] / max(d, 0.3)
    return ("wide" if k < 7 else "medium" if k < 16 else "close"), k
