"""event_sync_cut (from demo_freeze_v2 / demo_ambush / demo_rooftop / demo_cctv2): change camera exactly on a one-frame
event (lightning, a lamp going out, a hit): the outgoing shot ends on the story frame before it, the incoming shot opens
on the event itself, so the flash / blackout / impact lands on the cut. No new shots: it re-cuts existing ones."""
VERSION = "0.1"
SUMMARY = "change camera exactly on a one-frame event (lightning, lamp out, hit): both sides of the cut share the story frame"
PARAMS = {
    "at": {"type": "event", "required": True, "help": "the event the cut lands on (lightning, light_out, a contact)"},
    "from": {"type": "shot", "default": None, "help": "outgoing shot; default the one the cut shows just before the event"},
    "to": {"type": "shot", "default": None, "help": "incoming shot; default the covering shot with the biggest change of angle"},
    "before_s": {"type": "number", "min": 0.15, "max": 5, "default": 1.0, "help": "story seconds of the outgoing shot before the event"},
    "after_s": {"type": "number", "min": 0.15, "max": 5, "default": 1.0, "help": "story seconds of the incoming shot after the event"},
}
EXAMPLE = {"style": "event_sync_cut", "at": "event:near_miss_truck", "from": "R1_police_hood", "to": "M01_drone"}


def expand(a, C):
    from core.styles import angle_between, view_dir
    from tools.edit import load
    w = C.t(a["at"])
    fps = C.fps
    src = a["from"] or C.segs[C.seg_at(w - 0.01)]["shot"]
    r0, r1 = C.rep(src)["story"]
    lo = max(r0, w - a["before_s"] * fps)
    if w - lo < 3 or r1 < w - 0.5:
        raise ValueError(f"event_sync_cut: shot {src} does not run up to {a['at']} (it covers story f{r0:.0f}–f{r1:.0f}); set 'from'")
    hi = min(C.end, w + a["after_s"] * fps)
    if a["to"]:
        dst = a["to"]
        q0, q1 = C.rep(dst)["story"]
        if q0 > w + 0.5 or q1 < w + 3:
            raise ValueError(f"event_sync_cut: shot {dst} does not cover {a['at']} (it runs story f{q0:.0f}–f{q1:.0f}); pick a shot that does")
        hi = min(hi, q1)
    else:
        d0, _ = view_dir(C.track(src), w)
        cands = []
        for sid, sh in load(C.pdir, skip_styled=True).items():
            q0, q1 = sh["rep"]["story"]
            if sid == src or q0 > w + 0.5 or q1 < w + 6:
                continue
            d1, _ = view_dir(C.track(sid), w)
            bad = sum(1 for s, _ in sh["rep"]["checks"] if s in ("✗", "⚠"))
            pref = {"reaction": 2, "anchor": 1, "orientation": 1, "action": 1, "master": 1}.get(sh["rep"]["role"], 0)  # not back to intent
            cands.append((angle_between(d0, d1) >= 30, pref, -bad, angle_between(d0, d1), sid, q1))
        if not cands:
            raise ValueError(f"event_sync_cut: no other shot covers {a['at']}; add one (any camera skill) or set 'to'")
        *_, dst, q1 = max(cands)
        hi = min(hi, q1)
    C.splice(lo, hi, [
        {"shot": src, "in": round(lo, 3), "out": w, "why": f"sync cut: out on the frame before {a['at']}", "style": "event_sync_cut"},
        {"shot": dst, "in": w, "out": round(hi, 3), "why": f"sync cut: in on {a['at']} itself", "style": "event_sync_cut"}])


def checks(a, C, timeline):
    from core.styles import angle_between, view_dir
    w = C.t(a["at"])
    rows = []
    i = next((k for k, s in enumerate(timeline) if abs(s["in"] - w) < 0.01), None)
    if i is None or i == 0:
        return [("✗", f"no cut lands on {a['at']} (story f{w:.1f}); run apply again, or a later style re-cut this moment")]
    A, B = timeline[i - 1], timeline[i]
    ta = [f for f in C.track(A["shot"]) if A["in"] <= f["w"] < A["out"]]
    tb = [f for f in C.track(B["shot"]) if B["in"] <= f["w"] < B["out"]]
    last, first = ta[-1]["w"], tb[0]["w"]
    gap = first - last
    ok = last < w <= first + 1e-6 and gap <= 1.0 + 1e-6
    rows.append(("✓" if ok else "✗", f"cut {A['shot']} → {B['shot']} on {a['at']}: outgoing last frame f{last:.2f}, incoming first f{first:.2f}, "
                 f"event f{w:.2f}" + ("" if ok else " → the two sides do not meet on the event frame")))
    ang = angle_between(view_dir(ta, w)[0], view_dir(tb, w)[0])
    rows.append(("✓" if ang >= 30 else "⚠", f"angle change across the sync cut {ang:.0f}° (≥ 30° reads as a new camera, not a jump)"))
    return rows
