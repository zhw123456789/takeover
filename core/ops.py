"""The one list of things anybody (the UI buttons, or an LLM such as Claude) may ask the pipeline to do.

An LLM never writes geometry: it answers with {"ops": [...]} using only the ops below; describe() turns them into
plain sentences for a preview, validate() refuses anything unknown, and studio runs the accepted ones through the
same verified pipeline as the buttons (beats → apply; shots → compile + edit check + key frames; cut → edit tool).

Beat ops   {"op": "text", "id": "b03", "text": "..."}         rewrite a beat (controlled vocabulary, see the help)
           {"op": "tempo", "id": "b03", "value": "快|中|慢"}
           {"op": "climax", "id": "b03", "value": true}
           {"op": "insert", "id": "b03", "text": "..."}       new beat after b03 (no id: at the end)
           {"op": "move", "id": "b03", "to": 5}               0-based position
           {"op": "remove", "id": "b03"}
Shot ops   {"op": "shot", "shot": "x1_2_action", "do": "tight|loose|side|angle"}
           {"op": "shot", "shot": "x1_2_action", "do": "slowmo", "factor": 3}      (factor 1 = no slow motion)
Cut ops    {"op": "swap", "seg": 4, "shot": "M01_master"}     segment 4 (1-based, as on the board) shows another shot
           {"op": "pace", "asl": 1.4}                          average shot length in seconds, then re-cut
           {"op": "recut"}                                     throw away hand edits of the cut and re-cut
"""
import copy

BEAT_OPS = ("text", "tempo", "climax", "insert", "move", "remove")
VERBS = {"tight": "更紧", "loose": "更松", "side": "换到轴线另一侧", "angle": "换个角度", "slowmo": "慢放"}


def verbs_for(spec):
    """Which of the four camera buttons can change this kind of shot (measured: tests/run_all.py t_ops)."""
    sk, a = spec.get("skill"), spec.get("args", {})
    if sk == "mount":
        return ["angle"]  # a rig is bolted to the car: only which rig
    if sk == "follow" and a.get("mode") == "pan":
        return ["tight", "loose", "angle"]  # a static pan has no side of the car to switch to
    return ["tight", "loose", "side", "angle"]


def shot_verb(spec, rep, do, factor=None):
    """Same moves as the buttons in the previs inspector. Returns a new spec (hand-edited)."""
    sp = copy.deepcopy(spec)
    a = sp.setdefault("args", {})
    sk = sp.get("skill")
    if do in ("tight", "loose"):
        k = 1 if do == "tight" else -1
        if isinstance(a.get("to"), dict) and "fill" in a["to"]:
            a["to"]["fill"] = round(a["to"]["fill"] + 0.1 * k, 2)
            a.setdefault("from", {})["fill"] = round(a["from"].get("fill", 0.5) + 0.1 * k, 2)
        elif a.get("distance"):
            a["distance"] = round(a["distance"] * (0.8 if k > 0 else 1.25), 2)
        elif sk == "mount" and "offset" in a:  # (demo_tweak) a hand-placed rig can't move along the car: zoom the lens ×1.4 instead
            a["focal_mm"] = round(a.get("focal_mm", 35) * (1.4 if k > 0 else 1 / 1.4), 1)
        else:
            a["fill"] = round(min(1.3, max(0.3, a.get("fill", 0.8) + 0.12 * k)), 2)
    elif do == "side":
        a["side"] = "R" if a.get("side", "L") == "L" else "L"
    elif do == "angle":
        if sk == "moment":
            a["mode"] = {"ots": "profile", "profile": "reverse", "reverse": "ots"}[a.get("mode", "ots")]
        elif sk == "closeup":
            a["angle"] = (a.get("angle", 35) + 20) % 80
        elif sk == "mount":
            a["preset"] = {"hood": "door", "door": "rear", "rear": "bumper_back", "bumper_back": "hood", "shoulder": "face", "face": "shoulder"}.get(a.get("preset", "hood"), "hood")
        elif sk == "push_in":
            a["azimuth"] = (a.get("azimuth", 30) + 30) % 360
        elif sk == "follow":  # follow has no azimuth: cycle where the camera rides (behind → side → ahead → static pan)
            a["mode"] = {"trail": "side", "side": "ahead", "ahead": "pan", "pan": "trail"}.get(a.get("mode", "trail"), "trail")
        elif sk == "orbit":
            a["direction"] = "ccw" if a.get("direction", "cw") == "cw" else "cw"
        else:
            a["az_offset"] = (a.get("az_offset", 0) + 30) % 120
    elif do == "slowmo":
        f = float(factor or 3)
        sp["time"] = [t for t in sp.get("time", []) if t.get("skill") != "slow_mo"]
        if f > 1:
            evs = (rep or {}).get("events") or []
            ev = next((e for e in evs if e.get("kind") == "contact"), evs[0] if evs else None)
            old = next((t for t in spec.get("time", []) if t.get("skill") == "slow_mo"), None)
            at = old["args"]["at"] if old else (f"event:{ev['id']}" if ev else None)
            if not at:
                raise ValueError(f"{spec.get('id', '这个镜头')}里没有可以放慢的那一下")
            sp["time"].append({"skill": "slow_mo", "args": {"at": at, "factor": f, "before": 0.15, "after": 0.35}})
    else:
        raise ValueError(f"不认识的镜头操作：{do}")
    sp["generated"] = False
    return sp


def validate(ops, cards, shots, segs):
    """Raise ValueError (plain Chinese) on anything the pipeline can't do. cards/shots/segs: ids / count."""
    if not isinstance(ops, list) or not ops:
        raise ValueError("没有找到操作：回答里要有 {\"ops\": [...]} ")
    for o in ops:
        op = o.get("op")
        if op in BEAT_OPS:
            if op != "insert" and o.get("id") not in cards:
                raise ValueError(f"没有这张节拍卡：{o.get('id')}")
            if op == "tempo" and o.get("value") not in ("快", "中", "慢"):
                raise ValueError("节奏只能是 快 / 中 / 慢")
            if op in ("text", "insert") and not str(o.get("text", "")).strip():
                raise ValueError("改文字要给 text")
        elif op == "shot":
            if o.get("shot") not in shots:
                raise ValueError(f"没有这个镜头：{o.get('shot')}")
            if o.get("do") not in VERBS:
                raise ValueError(f"镜头操作只能是 {' / '.join(VERBS)}")
        elif op == "swap":
            if not (isinstance(o.get("seg"), int) and 1 <= o["seg"] <= segs):
                raise ValueError(f"剪辑里没有第 {o.get('seg')} 段（共 {segs} 段）")
            if o.get("shot") not in shots:
                raise ValueError(f"没有这个镜头：{o.get('shot')}")
        elif op == "pace":
            if not isinstance(o.get("asl"), (int, float)) or not 0.6 <= o["asl"] <= 6:
                raise ValueError("平均镜头长度要在 0.6–6 秒之间")
        elif op != "recut":
            raise ValueError(f"不认识的操作：{op}")


def describe(o, cards=None):
    """One plain sentence per op, for the preview before anything is applied."""
    cards = cards or {}
    c = lambda i: f"第 {cards[i][0]} 拍「{cards[i][1]}」" if i in cards else str(i)  # noqa: E731
    op = o.get("op")
    return {
        "text": lambda: f"把{c(o.get('id'))}改成「{o.get('text')}」",
        "tempo": lambda: f"{c(o.get('id'))}节奏改成「{o.get('value')}」",
        "climax": lambda: f"{c(o.get('id'))}{'标为' if o.get('value') else '取消'}高潮",
        "insert": lambda: f"在{c(o['id']) if o.get('id') else '最后'}后面加一拍「{o.get('text')}」",
        "move": lambda: f"把{c(o.get('id'))}挪到第 {o.get('to', 0) + 1} 位",
        "remove": lambda: f"删掉{c(o.get('id'))}（留在文件里，可恢复）",
        "shot": lambda: f"镜头 {o.get('shot')}：{VERBS.get(o.get('do'), o.get('do'))}" + (f" ×{o.get('factor')}" if o.get("do") == "slowmo" else ""),
        "swap": lambda: f"剪辑第 {o.get('seg')} 段换成镜头 {o.get('shot')}",
        "pace": lambda: f"整条剪辑平均每个镜头 {o.get('asl')} 秒，重新粗剪",
        "recut": lambda: "丢掉对剪辑的手改，重新自动粗剪",
    }.get(op, lambda: f"？{op}")()
