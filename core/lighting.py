"""Lighting a white box like a film set. Two layers, both opt-in (no field = the scene's own lights, exactly as before).

1. Whole film — story.json "light": one preset for every camera, so every angle sees the same sun and the cuts match.
   {"preset": "golden_hour", "sun_az": 60, "practicals": 0.3}
   presets: night (the scene as built) · golden_hour (sun 7° up, warm, long shadows) · blue_hour (sun just set: cool sky,
            warm practicals) · day (sun 55° up, white) · high_key (bright, soft, low contrast) · low_key (dark fill,
            hard contrast; light the faces with shot lights)
   sun_az: compass of the sun in scene degrees (0 = the sun sits toward −Z and its light travels toward +Z; 90 = sits toward −X)
   practicals: × on the scene's own lamps (street lamps, lanterns); default per preset
   exposure: replaces the preset's exposure shift. Lens extras live in story.json "look" (see backends/blender/build.py):
   "flare": "streaks" | "ghosts" (lens flare off bright lights), "motion_blur": shutter (long exposure: 2–4 drags light trails).

2. One shot — shot JSON "light": [...]: lamps placed around a subject relative to this camera (a film crew relights
   every set-up; the edit checks flag a key that jumps sides between two cuts). Each lamp is a spot aimed at the subject.
   {"kind": "rim", "on": "runner", "side": "left"}
   kind        azimuth° elev°  what it does
   key         45       40     main light from the front-side (alias: rembrandt — the triangle of light on the far cheek)
   split       90       5      exactly half the face lit
   butterfly   0        50     straight above the lens: a shadow under the nose, glamour
   fill        -40      10     soft, low, opposite side: lifts the shadows (power 0.35)
   rim         145      25     a bright edge along the silhouette, from behind and to the side
   back        180      35     a halo from straight behind
   silhouette  180      8      strong lamp behind the subject aimed at the lens + exposure −1.5: the subject goes black
                               against the glow (best with fog in the "look")
   azimuth is measured around the subject from the camera (0 = the lamp sits by the lens, 90 = beside the subject on the
   camera's `side`, 180 = straight behind the subject); elevation above the subject point.
   params: on (figure, figure.part, vehicle, object, group) · side right|left (default right; fill takes the other side
   of the key) · power × (default 1) · color hex · dist_m (default from the subject's size) · soft (lamp radius m: soft
   shadows) · az / el overrides · hold true (default: the direction is set once from the camera at mid-shot and the lamp
   then rides with the subject — a real lamp; false = it swings with the camera every frame) · from / to (story times,
   default the whole shot) · haze (how much the lamp lights fog, 0–1).
Pure Python; Blender only receives the lamps per frame (track frame "rig") and an exposure shift ("ev")."""
import math

from core.subjects import inside, occluders, subject_box

KINDS = {  # azimuth, elevation, relative power, colour, aim, haze
    "key": (45, 40, 1.0, "#fff1dc", "subject", 0.15),
    "rembrandt": (45, 40, 1.0, "#fff1dc", "subject", 0.15),
    "split": (90, 5, 1.0, "#fff1dc", "subject", 0.15),
    "butterfly": (0, 50, 1.0, "#fff4e6", "subject", 0.15),
    "fill": (-40, 10, 0.35, "#e6eeff", "subject", 0.05),
    "rim": (145, 25, 1.6, "#dce8ff", "subject", 0.3),
    "back": (180, 35, 1.4, "#e8eeff", "subject", 0.4),
    "silhouette": (180, 8, 4.0, "#f4f0ff", "camera", 1.0),
}
BASE = 160.0  # watts per m² of distance: a key of power 1 gives about 3× a street lamp's light on the subject
PRESETS = {
    # sun elevation (None = no sun), sun colour, sun strength, sky colour, sky strength, exposure shift, practicals, view look
    "night": None,
    "golden_hour": (7, "#ffa552", 4.5, "#e7a874", 0.9, 0.0, 0.35, "AgX - Medium High Contrast"),
    "blue_hour": (3, "#7d9bdc", 0.6, "#34558f", 1.6, 0.6, 1.0, "AgX - Base Contrast"),
    "day": (55, "#fff3e4", 4.0, "#cfdcec", 1.4, 0.0, 0.0, "AgX - Base Contrast"),
    "high_key": (60, "#ffffff", 3.0, "#eef2f6", 2.6, 0.6, 0.3, "AgX - Low Contrast"),
    "low_key": (None, None, 0, None, None, -0.4, 0.7, "AgX - Very High Contrast"),
}


def _n(v):
    L = math.sqrt(sum(x * x for x in v)) or 1.0
    return tuple(x / L for x in v)


def dress(rw, story):
    """Apply story.json "look" and "light" to a render world (in place) and return it."""
    if story.get("look"):
        rw["look"] = story["look"]
    L = story.get("light")
    if not L:
        return rw
    p = L.get("preset", "night")
    if p not in PRESETS:
        raise ValueError(f"light preset {p!r}: have {sorted(PRESETS)}")
    if PRESETS[p] is None:
        return rw
    el, scol, sstr, sky, skys, ev, prac, view = PRESETS[p]
    prac = L.get("practicals", prac)
    for lt in rw["lights"]:
        if lt["type"] == "sun":
            lt["strength"] = 0.0  # the preset's sun replaces the scene's own
        elif "watts" in lt:
            lt["watts"] = lt["watts"] * prac
    if el is not None:
        az = math.radians(L.get("sun_az", 60))
        e = math.radians(el)
        travel = (math.sin(az) * math.cos(e), -math.sin(e), math.cos(az) * math.cos(e))  # the way the light goes
        rw["lights"].append({"id": "preset_sun", "type": "sun", "dir": [round(v, 5) for v in travel], "color": scol,
                             "strength": sstr, "shadow": True})
    if sky is not None:
        rw["world"] = {"color": sky, "strength": skys}
    else:  # low key: the sky / ambient drops to a fifth
        rw["world"] = {**rw["world"], "strength": rw["world"]["strength"] * 0.2}
    rw["exposure"] = rw.get("exposure", 0.0) + L.get("exposure", ev)
    rw["view_look"] = view
    rw["light_preset"] = {"preset": p, "sun_el": el, "sun_az": L.get("sun_az", 60) if el is not None else None, "practicals": prac}
    return rw


def _size(world, st, ref):
    """How big the lit thing is (m): a body part ~0.5, else the largest side of its box. Sets the lamp distance and cone."""
    if isinstance(ref, str) and ref not in st["points"] and "." in ref:
        return 0.5
    try:
        lo, hi = subject_box(world, st, ref)
        return max(0.5, max(hi[i] - lo[i] for i in range(3)))
    except KeyError:
        return 1.8


def validate(lights, world):
    out = []
    for i, L in enumerate(lights):
        k = L.get("kind")
        if k not in KINDS:
            raise ValueError(f"light {i}: kind {k!r}; have {sorted(KINDS)}")
        if not L.get("on"):
            raise ValueError(f"light {i} ({k}): `on` is required — the subject the lamp lights, e.g. \"runner\" or \"hero.head\"")
        if L.get("side", "right") not in ("left", "right"):
            raise ValueError(f"light {i} ({k}): side must be left or right")
        out.append(L)
    return out


class Rig:
    """Per-frame lamps of one shot. place(c, w, st) → (rig dict, ev shift)."""

    def __init__(self, shot, world, frames_cam):
        from core.camfx import focus_point
        self.world, self.sid = world, shot["id"]
        self.lights = validate(shot.get("light") or [], world)
        self.fp = focus_point
        self.hold, self.size = {}, {}
        self.frames_cam = frames_cam  # (on, a, b) → (w, cam, subject point) at the middle of a lamp's window, for hold

    def _dir(self, i, L, cam, p):
        az0, el0 = KINDS[L["kind"]][:2]
        az, el = L.get("az", az0), L.get("el", el0)
        if L["kind"] == "fill" and "side" not in L:
            key = next((x for x in self.lights if x["kind"] in ("key", "rembrandt", "split")), None)
            side = key.get("side", "right") if key else "right"
        else:
            side = L.get("side", "right")
        s = 1 if side == "right" else -1
        v = _n((p[0] - cam[0], 0.0, p[2] - cam[2]))  # camera → subject, flat
        u = (-v[0], 0.0, -v[2])  # subject → camera
        r = (-v[2], 0.0, v[0])  # camera's right
        a, e = math.radians(az), math.radians(el)
        d = tuple(math.cos(a) * u[j] + math.sin(a) * s * r[j] for j in range(3))
        return _n((d[0] * math.cos(e), math.sin(e), d[2] * math.cos(e)))

    def place(self, c, w, st, w0, w1):
        rig, ev = {}, 0.0
        for i, L in enumerate(self.lights):
            a = self.world.t(L["from"]) if "from" in L else w0
            b = self.world.t(L["to"]) if "to" in L else w1
            if not (a - 1e-6 <= w <= b + 1e-6):
                continue
            p = self.fp(self.world, st, L["on"])
            if L.get("hold", True):
                if i not in self.hold:
                    _, cm, pm = self.frames_cam(L["on"], max(a, w0), min(b, w1))
                    self.hold[i] = self._dir(i, L, cm, pm)
                d = self.hold[i]
            else:
                d = self._dir(i, L, c["cam"], p)
            if i not in self.size:  # measured once: a lamp does not pump in and out as a figure's limbs move
                self.size[i] = _size(self.world, st, L["on"])
            size = self.size[i]
            dist = L.get("dist_m", max(2.2, 1.5 * size))
            pos = tuple(p[j] + d[j] * dist for j in range(3))
            _, _, pw, col, aim, haze = KINDS[L["kind"]]
            tgt = c["cam"] if aim == "camera" else p
            cone = 2 * math.degrees(math.atan(0.7 * size / dist)) + 10 if aim == "subject" else 110
            rig[f"{self.sid}.L{i}"] = {"pos": [round(x, 4) for x in pos], "dir": [round(tgt[j] - pos[j], 4) for j in range(3)],
                                      "watts": round(BASE * dist * dist * pw * L.get("power", 1.0), 1),
                                      "color": L.get("color", col), "spot_deg": round(min(150, max(12, cone)), 1),
                                      "radius": L.get("soft", 0.1 if L["kind"] in ("rim", "back") else 0.25),
                                      "haze": L.get("haze", haze), "target": [round(x, 4) for x in p], "kind": L["kind"],
                                      "on": L["on"].split(".")[0] if L["on"] not in st["points"] else L["on"]}
            if L["kind"] == "silhouette" or "ev" in L:
                ev += L.get("ev", -1.5)
        return rig, round(ev, 3)


def light_angles(cam, target, pos):
    """(azimuth°, elevation°) of a lamp around the target, measured from the camera as in KINDS (azimuth signed: + = right)."""
    v = _n((target[0] - cam[0], 0.0, target[2] - cam[2]))
    u, r = (-v[0], 0.0, -v[2]), (-v[2], 0.0, v[0])
    d = (pos[0] - target[0], pos[1] - target[1], pos[2] - target[2])
    h = math.hypot(d[0], d[2]) or 1e-9
    az = math.degrees(math.atan2(d[0] * r[0] + d[2] * r[2], d[0] * u[0] + d[2] * u[2]))
    return az, math.degrees(math.atan2(d[1], h))


def checks(shot, world, ctx, frames, statics, w0, w1):
    """Report rows: where each lamp sits, and ⚠ if a wall stands between it and the subject or it is inside the set."""
    rows = []
    for i, L in enumerate(shot.get("light") or []):
        name = f"{shot['id']}.L{i}"
        hit = [f for f in frames if name in f.get("rig", {})]
        if not hit:
            rows.append(("⚠", f"{L['kind']} light on {L['on']}: never on inside this shot (from/to outside story f{w0:.0f}–f{w1:.0f})"))
            continue
        fr = hit[len(hit) // 2]
        R = fr["rig"][name]
        az, el = light_angles(fr["cam"], R["target"], R["pos"])
        where = ("beside the lens" if abs(az) < 5 else "straight behind" if abs(az) > 175 else
                 f"{abs(az):.0f}° {'right' if az > 0 else 'left'} of the lens line")
        txt = (f"{L['kind']} light on {L['on']}: {where}, {el:.0f}° up, "
               f"{math.dist(R['pos'], R['target']):.1f} m, {R['watts']:.0f} W (screen f{fr['t']})")
        inbox = [n for n, lo, hi in statics if inside(R["pos"], lo, hi)]
        block = occluders(R["pos"], R["target"], statics)
        if inbox:
            rows.append(("⚠", f"{txt} — the lamp is inside {inbox[0]}: it lights nothing; set dist_m smaller or another side"))
        elif block:
            rows.append(("⚠", f"{txt} — {', '.join(block[:2])} stands between the lamp and {L['on']}; try the other side or a smaller dist_m"))
        else:
            rows.append(("✓", txt))
    return rows


KEYS = ("key", "rembrandt", "split", "butterfly")


def cut_rows(C, timeline):
    """[grammar] light: across each cut where both shots key-light the same subject, the key should stay on the same side
    of the screen (a key that jumps from screen-right to screen-left reads as a different time or place). Advice only."""
    T = [s for s in timeline if s["screen_s"] > 0]
    lit, jumps = 0, []
    for a, b in zip(T, T[1:]):
        def key_at(s, w):
            fr = min(C.track(s["shot"]), key=lambda f: abs(f["w"] - w))
            return {R["on"]: light_angles(fr["cam"], R["target"], R["pos"])[0] for R in fr.get("rig", {}).values()
                    if R.get("kind") in KEYS and "on" in R}
        ka, kb = key_at(a, a["out"]), key_at(b, b["in"])
        for on in set(ka) & set(kb):
            lit += 1
            if abs(ka[on]) > 5 and abs(kb[on]) > 5 and (ka[on] > 0) != (kb[on] > 0):
                jumps.append(f"{a['shot']}→{b['shot']} ({on}: key {'right' if ka[on] > 0 else 'left'} → {'right' if kb[on] > 0 else 'left'})")
    if not lit:
        return []
    return [("✓" if not jumps else "⚠", f"[grammar] light: {lit - len(jumps)}/{lit} cuts keep the key light on the same side"
             + (f"; jumps: {jumps[:3]} → flip `side` on one of the shots" if jumps else ""))]
