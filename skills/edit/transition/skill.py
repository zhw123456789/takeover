"""transition: the named optical transitions an editor puts on ONE cut — fade in from black (start of the film), fade to
black (end), fade through black (on a cut), cross dissolve, wipe (left / right / up / down), iris out → iris in (a circle
closes on a point to black, then opens on the next shot), double exposure (two pictures held at a constant mix).

`at` snaps to the nearest cut of the timeline (within 0.5 s). The transition is centred on the cut and is `frames` screen
frames long: half of it is the end of the outgoing segment, half the start of the incoming one, so the length of the film
and every cut point stay exactly where they were. Nothing is re-cut; the two segments only carry a "transitions" entry
that preview / sample (tools/director.py frame_image) turn into the finished frame.

Dissolve and wipe show both shots on the same screen frame, so for those frames the outgoing shot must keep running past
the cut and the incoming one must already run before it (each shot's compiled story range must cover the overlap). Both
pictures always sample the same story frame: when the other shot's track has no frame at exactly that story frame (a
fractional start, a speed ramp on one side), it is copied as <shot>__S<n>t<side> with a time map that lines up: a 1:1 copy
on the same frame grid when the shot on screen plays 1:1, else split's way (the same start + the same time skills).
Fade and iris go through black, so they need no overlap.
Double exposure (kind "double") is a dissolve that does not ramp: every frame of it is the same `mix` of the outgoing and
the incoming shot (so it needs the same overlap), or — with `with` — of the shot on screen and a named third shot on the
same story frame (that one only has to cover the stretch; it works at the start / end of the film too).

The segments only carry marks while the styles run; `finalize` (called by core/styles.apply after every style, so a
speed_ramp / dutch listed later still lines up) builds the copies and the per-frame table:
  seg["transitions"] = [{"by", "kind", "side": "out"|"in", "where": "cut"|"start"|"end", "c", "n", "dir", "center",
                         "mix", "with", "other", "frames": [[t_own, t_other|None, j, cx, cy], ...]}]
j = index of the frame inside the whole transition (0..n-1); cx, cy = iris centre on screen (0..1, y down)."""
import json
import math

VERSION = "0.1"
SUMMARY = "fade in / fade out / fade through black, cross dissolve, wipe, iris or double exposure on one cut (snaps to the nearest cut)"
KINDS = ("dissolve", "fade", "wipe", "iris", "double")
OVERLAP = ("dissolve", "wipe")  # both shots on screen at once
DIRS = ("left", "right", "up", "down")
SNAP_S = 0.5
PARAMS = {
    "at": {"type": "any", "required": True,
           "help": "the cut: story frame or event ref, snapped to the nearest cut within 0.5 s; 0 or \"start\" = the first frame of the film, \"end\" = the last"},
    "kind": {"type": "choice", "choices": list(KINDS), "default": "dissolve",
             "help": "dissolve = cross dissolve; fade = from black (start) / to black (end) / through black (cut); wipe = an edge pushes the new shot in; iris = circle closes on a point, opens on the next shot; double = double exposure 二重曝光: both pictures held at a constant mix"},
    "frames": {"type": "number", "min": 2, "max": 48, "default": 12,
               "help": "screen frames of the whole transition, centred on the cut (12 = 0.5 s at 24 fps)"},
    "dir": {"type": "choice", "choices": list(DIRS), "default": None,
            "help": "wipe only: the way the edge travels (left = the new shot comes in from the right edge); default left"},
    "center": {"type": "string", "default": None, "help": "iris only: subject id the circle closes on / opens on; default the screen centre"},
    "mix": {"type": "number", "min": 0.1, "max": 0.9, "default": None,
            "help": "double only: how much of the second picture (the incoming shot, or `with`) is in every frame; default 0.5"},
    "with": {"type": "shot", "default": None,
             "help": "double only: superimpose this shot (on the same story frame) instead of the incoming one, e.g. a close-up of a face over a wide"},
}
EXAMPLE = {"style": "transition", "at": "event:police_turn1+1.5s", "kind": "dissolve", "frames": 12}
EXAMPLES = [EXAMPLE, {"style": "transition", "at": "event:police_turn1+1.5s", "kind": "double", "mix": 0.5, "frames": 24}]


def two_shot(a):
    """True when the transition shows the two shots of the cut together (dissolve, wipe, double without `with`)."""
    return a["kind"] in OVERLAP or (a["kind"] == "double" and not a.get("with"))
ACTION_KINDS = ("contact", "windup", "turn", "impact", "land", "throw", "clash", "grab", "fall")


def validate(a, world, pdir):
    from core.styles import StyleError, _check_time
    v, kind = a["at"], a["kind"]
    if isinstance(v, str) and v in ("start", "end"):
        if two_shot(a):
            raise StyleError(f"transition: a {kind} needs two shots, and the {v} of the film has only one; "
                             f"use kind \"fade\" (fade {'in from' if v == 'start' else 'out to'} black) or \"iris\" there"
                             + (", or give the double exposure a second picture with 'with'" if kind == "double" else ""))
    else:
        _check_time(world, "transition", "at", v)
    if a["dir"] is not None and kind != "wipe":
        raise StyleError(f"transition: 'dir' is only for kind \"wipe\" (got kind {kind!r}); drop it")
    if a["center"] is not None:
        if kind != "iris":
            raise StyleError(f"transition: 'center' is only for kind \"iris\" (got kind {kind!r}); drop it")
        cast = list(world.figures) + list(world.vehicles or {})
        if a["center"] not in cast:
            raise StyleError(f"transition: there is no subject {a['center']!r} to close the iris on; subjects here: {', '.join(cast)}")
    for k in ("mix", "with"):
        if a.get(k) is not None and kind != "double":
            raise StyleError(f"transition: '{k}' is only for kind \"double\" (double exposure; got kind {kind!r}); drop it")
    if int(a["frames"]) != a["frames"]:
        raise StyleError(f"transition: 'frames' must be a whole number of screen frames, got {a['frames']}")


# ---- where the transition goes -----------------------------------------------------------------------------------
def cuts(segs):
    """(story frame, index of the outgoing segment) for every real cut: neighbours showing different shots."""
    return [(segs[i]["out"], i) for i in range(len(segs) - 1) if segs[i]["shot"] != segs[i + 1]["shot"]]


def _cut_txt(C, c, i):
    return f"f{c:g} ({C.segs[i]['shot']} → {C.segs[i + 1]['shot']})"


def snap(a, C):
    """(story frame c, outgoing segment index or None, incoming segment index or None, where)."""
    v, segs = a["at"], C.segs
    end = segs[-1]["out"]
    w = 0.0 if v == "start" else end if v == "end" else C.t(v)
    cand = [(c, i, i + 1, "cut") for c, i in cuts(segs)]
    if not two_shot(a):  # one-shot transitions: the first and the last frame of the film are places too
        cand += [(segs[0]["in"], None, 0, "start"), (end, len(segs) - 1, None, "end")]
    best = min(cand, key=lambda x: abs(x[0] - w)) if cand else None
    if best is None or abs(best[0] - w) > SNAP_S * C.fps + 1e-6:
        near = sorted(cuts(segs), key=lambda x: abs(x[0] - w))[:4]
        listed = ", ".join(f"{_cut_txt(C, c, i)} {abs(c - w) / C.fps:.2f} s away" for c, i in sorted(near))
        hint = ' (the very start / end of the film take kind "fade" or "iris")' if two_shot(a) and (w < C.fps or w > end - C.fps) else ""
        raise ValueError(f"transition: there is no cut within {SNAP_S} s of {json.dumps(v)} (story f{w:.1f}); "
                         f"nearest cuts: {listed or 'none'}{hint}")
    return best


def _frames(C, seg, n, head):
    """The first (head) / last n screen frames of segment seg on its own shot's track."""
    fr = [f for f in C.track(seg["shot"]) if seg["in"] <= f["w"] < seg["out"]]
    return fr[:n] if head else fr[len(fr) - n:] if n else []


def halves(a, where):
    n = int(a["frames"])
    return (n // 2, n - n // 2) if where == "cut" else (0, n) if where == "start" else (n, 0)


def _story_end(C, sid):
    return C.rep(sid)["story"]


def overlap_problem(C, A, B, c, n):
    """None, or a plain sentence why a dissolve / wipe of n frames does not fit on the cut A → B at story frame c."""
    na, nb = n // 2, n - n // 2
    fa = [f for f in C.track(A["shot"]) if A["in"] <= f["w"] < A["out"]]
    fb = [f for f in C.track(B["shot"]) if B["in"] <= f["w"] < B["out"]]
    (b0, _), (_, a1) = _story_end(C, B["shot"]), _story_end(C, A["shot"])
    if len(fa) < na or len(fb) < nb:
        short = A["shot"] if len(fa) < na else B["shot"]
        return (f"{short} is only {min(len(fa), len(fb))} frames on screen next to this cut, too short for half of a "
                f"{n}-frame transition; use 'frames' ≤ {2 * min(len(fa), len(fb))}")
    ka = sum(1 for f in fa if f["w"] >= b0 - 0.01)  # outgoing frames the incoming shot also covers
    kb = sum(1 for f in fb if f["w"] <= a1 + 0.01)  # incoming frames the outgoing shot also covers
    if ka >= na and kb >= nb:
        return None
    why = []
    if ka < na:
        why.append(f"{B['shot']} only starts at story f{b0:g} (it would have to start by f{fa[len(fa) - na]['w']:g}, "
                   f"{na} frames before the cut)")
    if kb < nb:
        why.append(f"{A['shot']} already stops at story f{a1:g} (it would have to run to f{fb[nb - 1]['w']:g}, {nb} frames after the cut)")
    mx = min(2 * ka + 1, 2 * kb, len(fa) * 2 + 1, len(fb) * 2)
    return " and ".join(why) + (f"; use 'frames' ≤ {mx}" if mx >= 2 else "; not even a 2-frame overlap fits on this cut")


def expand(a, C):
    c, io, ii, where = snap(a, C)
    kind, n = a["kind"], int(a["frames"])
    if two_shot(a):
        A, B = C.segs[io], C.segs[ii]
        for s in (A, B):
            if s.get("split") or s.get("hud"):
                raise ValueError(f"transition: a {kind} cannot run into or out of a {'two-up' if s.get('split') else 'CCTV'} "
                                 f"segment ({s['shot']} at f{c:g}); use kind \"fade\" or \"iris\" there, or a hard cut")
        why = overlap_problem(C, A, B, c, n)
        if why:
            ok = [_cut_txt(C, x, i) for x, i in cuts(C.segs) if x != c and not overlap_problem(C, C.segs[i], C.segs[i + 1], x, n)]
            raise ValueError(f"transition: a {n}-frame {kind} on the cut at {_cut_txt(C, c, io)} needs both shots on screen together, "
                             f"but {why}; or move it to a cut where both shots run on"
                             + (f" ({', '.join(ok[:4])})" if ok else " (none in this cut)") + ', or use kind "fade" / "iris" (through black, no overlap needed)')
    else:
        na, nb = halves(a, where)
        for idx, k, head in ((io, na, False), (ii, nb, True)):
            if idx is not None and k and len(_frames(C, C.segs[idx], 10 ** 6, True)) < k:
                raise ValueError(f"transition: {C.segs[idx]['shot']} is on screen for fewer than {k} frames at f{c:g}; use a smaller 'frames'")
        if a.get("with"):  # double exposure with a named shot: it must not be on this cut and must cover the whole hold
            X = a["with"]
            here = [C.segs[i]["shot"] for i in (io, ii) if i is not None]
            if X in here or any(C.spec(sid).get("style_of") == X for sid in here):
                raise ValueError(f"transition: 'with' names {X}, which is already on this cut; leave 'with' out to double-expose "
                                 f"the two shots of the cut, or name a third shot")
            ws = [f["w"] for f in (_frames(C, C.segs[io], na, False) if io is not None else [])] + \
                 [f["w"] for f in (_frames(C, C.segs[ii], nb, True) if ii is not None else [])]
            if ws and not C.covers(X, min(ws), max(ws)):
                r0, r1 = C.rep(X)["story"]
                raise ValueError(f"transition: {X} runs story f{r0:g}–f{r1:g}, but the double exposure needs it over f{min(ws):g}–f{max(ws):g}; "
                                 f"pick a shot that covers it (or a smaller 'frames')")
    mark = {"by": C.index, "kind": kind, "where": where, "c": round(c, 3), "n": n,
            "dir": a["dir"] or ("left" if kind == "wipe" else None), "center": a["center"],
            "mix": (0.5 if a.get("mix") is None else a["mix"]) if kind == "double" else None, "with": a.get("with")}
    for idx, side in ((io, "out"), (ii, "in")):
        if idx is not None:
            s = C.segs[idx]
            C.segs[idx] = {**s, "transitions": [t for t in s.get("transitions", []) if t["by"] != C.index] + [{**mark, "side": side}]}


# ---- after every style: copies that line up + the per-frame table ---------------------------------------------------
def _other_frames(C, own, other, ws, tag):
    """(shot id, [track frame of that shot at each story frame in ws]) — the other picture on exactly the same story
    frames as `own`. Uses `other` itself when its track has those frames, else a lined-up copy (see module doc)."""
    def lookup(sid):
        idx = {round(f["w"], 3): f["t"] for f in C.track(sid)}
        ts = [idx.get(round(w, 3)) for w in ws]
        return ts if all(t is not None for t in ts) else None
    ts = lookup(other)
    if ts:
        return other, ts
    so, sx = C.spec(own), C.spec(other)
    (r0, _), (x0, x1) = C.rep(own)["story"], C.rep(other)["story"]
    if not so.get("time"):  # own plays 1:1: a 1:1 copy whose start sits on own's frame grid (≤ 1 frame earlier)
        start, time = r0 + math.floor(x0 - r0 + 1e-6), []
    else:  # time skills: the same start + the same time skills as own → identical time maps (split's way)
        start, time = r0, so.get("time", [])
    base = sx.get("style_of", other) if sx.get("style") else other
    nid = f"{base}__S{tag}"
    try:
        C.write_shot({**sx, "id": nid, "range": [round(start, 3), x1], "time": time, "style": "transition", "style_of": base, "generated": False})
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"transition: could not line up {other} with {own} ({e}); pick another cut or kind \"fade\"")
    ts = lookup(nid)
    if not ts:
        raise ValueError(f"transition: {other} cannot be put on the same story frames as {own} at f{ws[0]:.1f}–f{ws[-1]:.1f}; "
                         f"pick another cut or kind \"fade\"")
    return nid, ts


def _centre(C, sid, w, subject):
    if not subject:
        return 0.5, 0.5
    from core.styles import screen_pos
    try:
        p = screen_pos(C, sid, w, subject)
    except Exception:  # noqa: BLE001
        p = None
    if not p:
        return 0.5, 0.5
    return round(min(0.95, max(0.05, (p[0] + 1) / 2)), 4), round(min(0.95, max(0.05, (1 - p[1]) / 2)), 4)


def finalize(C):
    """Turn the marks into finished entries on the final cut (called once by core/styles.apply after every style)."""
    groups = {}
    for i, s in enumerate(C.segs):
        for t in s.get("transitions", []):
            groups.setdefault(t["by"], []).append((i, t))
    keep = {}  # segment index → entries
    for by, items in sorted(groups.items()):
        m = items[0][1]
        c, where = m["c"], m["where"]
        io = next((i for i, t in items if t["side"] == "out" and abs(C.segs[i]["out"] - c) < 1e-3), None)
        ii = next((i for i, t in items if t["side"] == "in" and abs(C.segs[i]["in"] - c) < 1e-3), None)
        need_o, need_i = where in ("cut", "end"), where in ("cut", "start")
        if (need_o and io is None) or (need_i and ii is None) or (io is not None and ii is not None and ii != io + 1):
            C.notes.append(f"transition (style {by}): the cut at f{c:g} is no longer in the cut (a later style re-cut it); dropped")
            continue
        n, kind = m["n"], m["kind"]
        pair = kind in OVERLAP or (kind == "double" and not m.get("with"))
        if pair:
            why = overlap_problem(C, C.segs[io], C.segs[ii], c, n)
            if why:
                raise ValueError(f"transition: after the later styles the {kind} at f{c:g} no longer fits: {why}")
        na, nb = (n // 2, n - n // 2) if where == "cut" else (0, n) if where == "start" else (n, 0)
        fa = _frames(C, C.segs[io], na, False) if io is not None else []
        fb = _frames(C, C.segs[ii], nb, True) if ii is not None else []
        if len(fa) < na or len(fb) < nb:
            raise ValueError(f"transition: at f{c:g} a segment is shorter than half the {n}-frame transition; use a smaller 'frames'")
        base = {k: m.get(k) for k in ("by", "kind", "where", "c", "n", "dir", "center", "mix", "with")}
        for idx, side, own_fr, j0, oth in ((io, "out", fa, 0, ii), (ii, "in", fb, na, io)):
            if idx is None or not own_fr:
                continue
            sid = C.segs[idx]["shot"]
            other, ts = None, [None] * len(own_fr)
            if pair:
                other, ts = _other_frames(C, sid, C.segs[oth]["shot"], [f["w"] for f in own_fr], f"{by}t{side}")
            elif kind == "double":  # with a named shot: that shot on the same story frames
                other, ts = _other_frames(C, sid, m["with"], [f["w"] for f in own_fr], f"{by}t{side}")
            rows = []
            for j, (f, to) in enumerate(zip(own_fr, ts)):
                cx, cy = _centre(C, sid, f["w"], m["center"]) if kind == "iris" else (0.5, 0.5)
                rows.append([f["t"], to, j0 + j, cx, cy])
            keep.setdefault(idx, []).append({**base, "side": side, "other": other, "frames": rows})
    for i, s in enumerate(C.segs):
        if "transitions" in s:
            s = {k: v for k, v in s.items() if k != "transitions"}
            if keep.get(i):
                s["transitions"] = keep[i]
            C.segs[i] = s
    for i, trs in keep.items():  # two transitions on one segment must not overlap on screen
        ts = [set(r[0] for r in t["frames"]) for t in trs]
        if len(ts) > 1 and ts[0] & ts[1]:
            raise ValueError(f"transition: {C.segs[i]['shot']} is too short for a transition at both ends "
                             f"(f{trs[0]['c']:g} and f{trs[1]['c']:g} overlap); use smaller 'frames'")


# ---- checks ----------------------------------------------------------------------------------------------------------
def _name(t):
    if t["kind"] == "fade":
        return {"start": "fade in from black", "end": "fade out to black"}.get(t["where"], "fade through black")
    if t["kind"] == "iris":
        return {"start": "iris in from black", "end": "iris out to black"}.get(t["where"], "iris out → iris in")
    if t["kind"] == "double":
        return f"double exposure (mix {t.get('mix') or 0.5:g}" + (f" with {t['with']})" if t.get("with") else ")")
    return f"wipe {t['dir']}" if t["kind"] == "wipe" else "cross dissolve"


def checks(a, C, timeline):
    rows = []
    mine = [(i, t) for i, s in enumerate(timeline) for t in s.get("transitions", []) if t["by"] == C.index]
    if not mine:
        return [("✗", f"the transition at {json.dumps(a['at'])} is not in the cut (a later style re-cut this stretch?) → apply again or move 'at'")]
    t0 = mine[0][1]
    c, kind, where = t0["c"], t0["kind"], t0["where"]
    sides = {t["side"]: (i, t) for i, t in mine}
    nf = sum(len(t["frames"]) for _, t in mine)
    io = sides.get("out", (None,))[0]
    ii = sides.get("in", (None,))[0]
    pair = " → ".join(timeline[i]["shot"] for i in (io, ii) if i is not None)
    at_s = timeline[ii]["start_s"] if ii is not None else timeline[io]["start_s"] + timeline[io]["screen_s"]
    ok_len = nf == t0["n"]
    rows.append(("✓" if ok_len else "✗", f"{_name(t0)} at {at_s:.2f} s (story f{c:g}, {pair}): {nf} frames ({nf / C.fps:.2f} s)"
                 + ("" if ok_len else f", asked {t0['n']} → a segment is too short, apply again")))
    if kind in OVERLAP or kind == "double":
        bad, ws = 0, []
        for i, t in mine:
            own = {f["t"]: f["w"] for f in C.track(timeline[i]["shot"])}
            oth = {f["t"]: f["w"] for f in C.track(t["other"])} if t.get("other") else {}
            for r in t["frames"]:
                w = own.get(r[0])
                ws.append(w if w is not None else -1)
                if w is None or r[1] not in oth or abs(oth[r[1]] - w) > 1e-3:
                    bad += 1
        rows.append(("✓" if not bad else "✗", f"overlap covered by both shots: every frame of the {_name(t0)} shows both on the same story frame "
                     f"(f{min(ws):g}–f{max(ws):g})" if not bad else f"{bad} frames of the {kind} have no picture of the other shot on the same story frame → apply again"))
    else:
        rows.append(("✓", f"through black: no overlap needed ({'each shot closes / opens on its own frames' if where == 'cut' else 'one shot'})"
                     + (f"; the iris closes on {t0['center']}" if kind == "iris" and t0.get("center") else "")))
    if kind in ("dissolve", "iris", "double") and where == "cut":
        near = [e for e in C.W["events"] if e.get("kind") in ACTION_KINDS and abs(e["f"] - c) <= 8]
        act = [timeline[i]["shot"] for i in (io, ii) if i is not None and timeline[i].get("role") == "action" and timeline[i]["screen_s"] < 1.0]
        art = "an" if kind == "iris" else "a"
        kind = "double exposure" if kind == "double" else kind
        if near or act:
            what = f"{near[0]['id']} ({near[0]['kind']}) is {abs(near[0]['f'] - c):.0f} frames from it" if near else f"{act[0]} is a short action shot"
            rows.append(("⚠", f"[grammar] {art} {kind} on a fast action cut ({what}): transitions slow the cut down and soften the hit — "
                         f"use a hard cut (or smash_cut) here and keep the {kind} for time passing / the end"))
        else:
            rows.append(("✓", f"[grammar] the {kind} is not on a fast action cut (no action event within 8 frames)"))
    first = min(t["by"] for s in timeline for t in s.get("transitions", []))
    if C.index == first:  # overuse: once for the whole film
        ids = {t["by"] for s in timeline for t in s.get("transitions", []) if t["kind"] != "fade"}
        total = sum(s["screen_s"] for s in timeline)
        over = total < 20 and len(ids) > 2
        rows.append(("⚠" if over else "✓", f"[grammar] {len(ids)} non-fade transition(s) in a {total:.1f} s film"
                     + (" — overuse: in a film under 20 s keep at most 2, hard cuts carry the rest" if over else "")))
    return rows


# ---- compositing (preview / sample) ------------------------------------------------------------------------------
def level(t, r):
    """How much of the picture is visible for a through-black kind (fade / iris): 1 = all, 0 = black."""
    n, j = t["n"], r[2]
    if t["where"] == "start":
        return j / max(n - 1, 1)
    if t["where"] == "end":
        return 1 - j / max(n - 1, 1)
    na = n // 2
    return 1 - (j + 1) / na if j < na else (j - na + 1) / (n - na)


def compose(im, other, t, r, size):
    """One finished screen frame: own picture `im` (already sized), `other` = the other shot on the same story frame
    (dissolve / wipe), t = the segment's transition entry, r = this frame's row [t_own, t_other, j, cx, cy]."""
    from PIL import Image, ImageDraw
    W, H = size
    kind = t["kind"]
    if kind == "double":  # constant mix; mix = weight of the second picture (the incoming shot, or `with`)
        if other is None:
            return im
        mix = 0.5 if t.get("mix") is None else t["mix"]
        if t.get("with") or t["side"] == "out":
            return Image.blend(im, other, mix)
        return Image.blend(other, im, mix)
    if kind in OVERLAP:
        p = (r[2] + 1) / (t["n"] + 1)  # 0 = all outgoing, 1 = all incoming
        a, b = (im, other) if t["side"] == "out" else (other, im)
        if other is None:
            return im
        if kind == "dissolve":
            return Image.blend(a, b, p)
        mask = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(mask)
        dr = t.get("dir") or "left"
        if dr == "left":
            d.rectangle([round((1 - p) * W), 0, W, H], fill=255)
        elif dr == "right":
            d.rectangle([0, 0, round(p * W) - 1, H], fill=255)
        elif dr == "up":
            d.rectangle([0, round((1 - p) * H), W, H], fill=255)
        else:
            d.rectangle([0, 0, W, round(p * H) - 1], fill=255)
        return Image.composite(b, a, mask)
    lv = max(0.0, min(1.0, level(t, r)))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    if kind == "fade":
        return Image.blend(black, im, lv)
    cx, cy = r[3] * W, r[4] * H  # iris: a circle around the centre, black outside
    R = max(math.hypot(x - cx, y - cy) for x in (0, W) for y in (0, H)) * lv
    if R <= 0.5:
        return black
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).ellipse([cx - R, cy - R, cx + R, cy + R], fill=255)
    return Image.composite(im, black, mask)
