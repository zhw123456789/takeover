"""reaction_insert: right after an event, cut to someone reacting — the one it happened to, the one who did it, or a
bystander (the runner's eyes in the mirror, a pedestrian jumping back, the cop grabbing the radio). Uses a reaction /
close shot of `who` if the project has one; otherwise writes one (closeup for people, a windscreen mount on the driver
for vehicles)."""
VERSION = "0.1"
SUMMARY = "cut to a reaction / insert right after an event (the victim, the doer or a bystander); writes the shot if needed"
PARAMS = {
    "after": {"type": "event", "required": True, "help": "the event being reacted to"},
    "who": {"type": "string", "default": None, "help": "subject id of the reacting person / vehicle; default the event's subject or defender"},
    "len": {"type": "number", "min": 0.3, "max": 3, "default": 0.8, "help": "story seconds the reaction holds"},
    "delay": {"type": "number", "min": 0, "max": 1.5, "default": 0.1, "help": "story seconds after the event before cutting to it"},
}
EXAMPLE = {"style": "reaction_insert", "after": "event:near_miss_truck", "who": "runner", "len": 0.7}


def validate(a, world, pdir):
    from core.styles import StyleError
    cast = set(world.figures) | set(world.vehicles or [])
    if a["who"] is not None and a["who"] not in cast:
        raise StyleError(f"reaction_insert: 'who' must be one of the cast / vehicles: {', '.join(sorted(cast))}; got {a['who']!r}")


def _who(a, C):
    if a["who"]:
        return a["who"]
    e = C.world.event(a["after"][6:].split("+")[0].split("-")[0])
    cast = set(C.world.figures) | set(C.world.vehicles or [])
    for k in ("defender", "subject", "who", "actor"):
        if e.get(k) in cast:
            return e[k]
    return list(C.world.axis)[0]


def expand(a, C):
    from core.styles import covering, subjects_of
    who = _who(a, C)
    t0 = C.t(a["after"]) + a["delay"] * C.fps
    t1 = min(C.end, t0 + a["len"] * C.fps)
    have = [s for s in covering(C, t0, t1) if who in subjects_of(C, s) and C.rep(s)["role"] == "reaction"]
    if have:
        sid = have[0]
    else:
        sid = f"S{C.index}_react_{who}"
        if who in C.world.figures:
            args, skill = {"who": who, "at": a["after"], "focal_mm": 50}, "closeup"
        else:
            args, skill = {"subject": who, "preset": "bumper_back"}, "mount"
        C.write_shot({"id": sid, "beat": f"REACTION · {who} after {a['after']}", "role": "reaction", "skill": skill, "args": args,
                      "range": [round(t0, 3), round(min(C.end, t1 + 0.5 * C.fps), 3)], "time": [], "style": "reaction_insert",
                      "max_speed": 60, "max_turn": 200})
    C.splice(t0, t1, [{"shot": sid, "in": round(t0, 3), "out": round(t1, 3), "style": "reaction_insert",
                       "why": f"reaction: {who} after {a['after']}"}])


def checks(a, C, timeline):
    from core.styles import subjects_of
    who = _who(a, C)
    t0 = C.t(a["after"]) + a["delay"] * C.fps
    seg = next((s for s in timeline if s.get("style") == "reaction_insert" and t0 - 6 <= s["in"] <= t0 + 0.6), None)
    if not seg:
        return [("✗", f"no reaction segment right after {a['after']} (a later style re-cut it?)")]
    rows = [("✓", f"{seg['shot']} cuts in {a['delay']:.2f} s after {a['after']} and holds {seg['screen_s']:.2f} s on screen")]
    rows.append(("✓" if who in subjects_of(C, seg["shot"]) else "⚠", f"the insert is on {who}"))
    bad = [m for s, m in C.rep(seg["shot"])["checks"] if s == "✗"]
    rows += [("✗", f"{seg['shot']}: {m}") for m in bad[:2]]
    return rows
