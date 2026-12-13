"""cut_on_action: the automatic rough cut (tools/edit.py cut) with a chosen pace: intent → cut into the action shot a few
frames before contact → reaction, anchor wides between beats. Defines the base cut the other styles splice into."""
VERSION = "0.1"
SUMMARY = "hard cuts on the action point (intent → action → reaction), anchor wides between beats; sets the pace"
PARAMS = {
    "pace": {"type": "number", "min": 0.6, "max": 6.0, "default": None,
             "help": "target average shot length in seconds; leave out for 1.6 s (fights) / 1.8 s (vehicles)"},
    "pre_frames": {"type": "number", "min": 0, "max": 12, "default": 4,
                   "help": "cut into the action shot this many story frames before contact"},
}
EXAMPLE = {"style": "cut_on_action", "pace": 1.4}


def expand(a, C):
    # the base cut was already built by core.styles.apply (cut_on_action defines it); mark its action cuts
    for s in C.segs:
        if s.get("why", "").startswith("action: cut on action"):
            s["style"] = "cut_on_action"
    if a.get("pace"):
        C.target_asl = a["pace"]


def checks(a, C, timeline):
    rows = []
    pre = a.get("pre_frames", 4)
    keys = {e["id"]: e for e in C.W["events"] if e.get("kind") == "contact" and e.get("subject")}
    n = 0
    for s in C.segs:
        if s.get("style") != "cut_on_action":
            continue
        inside = [e for e in keys.values() if s["in"] - 0.5 <= e["f"] <= s["out"] + pre + 1]
        if not inside:
            continue
        e = min(inside, key=lambda e: abs(e["f"] - s["in"]))
        lead = e["f"] - s["in"]
        n += 1
        if lead < 0:
            rows.append(("✗", f"{s['shot']} starts {-lead:.1f} frames after {e['id']}: the hit is missed; start it before contact"))
        elif lead > pre + 6:
            rows.append(("⚠", f"{s['shot']} starts {lead:.1f} frames before {e['id']} (asked for {pre}): the cut is not on the action"))
        else:
            rows.append(("✓", f"cut into {s['shot']} {lead:.1f} frames before {e['id']}"))
    if not n:
        rows.append(("⚠", "no action cut left in the final cut (the project has no contact with an action shot, or a later style replaced it)"))
    return rows
