"""Layer 1, beats: the story as a row of one-sentence cards, the layer a non-expert edits.

A card = {"id", "text", "kind", "tempo": 快|中|慢, "climax": bool, "locked": bool, "source": 推断|模板|手改, "params": {...}}.
- derive(story, scene)   story.json spec -> cards (back-inferred, marked 推断)
- parse(text, ...)       one sentence -> kind + params, from a controlled vocabulary; unknown words give a plain-language
                         error that says what can be written instead
- to_spec(cards, ...)    cards -> story.json spec (fights: a phrase of exchanges; chases: a route built on the scene's
                         road grid, crossing traffic and overtakes placed at the right intersections)
- from_idea(text, ...)   one line -> a full card row from templates (no LLM): counts, ordering and features are read
                         from the line; locked / hand-edited cards of an existing row are kept in place
Everything is deterministic, so a card edit can be checked and diffed.
"""
import itertools
import math
import re

TEMPO = {"快": "fast", "中": "normal", "慢": "slow"}
TEMPO_ZH = {v: k for k, v in TEMPO.items()}

# ---------------------------------------------------------------------------------------------------------------------
# fights
# ---------------------------------------------------------------------------------------------------------------------
ATTACK_W = [("高劈", "slash_high"), ("劈", "slash_high"), ("横扫", "slash_side"), ("横砍", "slash_side"), ("扫", "slash_side"),
            ("直刺", "thrust"), ("刺", "thrust"), ("飞踢", "kick_front"), ("踢", "kick_front")]
ATTACK_ZH = {"slash_high": "高劈", "slash_side": "横扫", "thrust": "直刺", "kick_front": "踢"}
DEFENSE_W = [("倒地", "down"), ("击倒", "down"), ("中招", "hit"), ("被踢中", "hit"), ("踢中", "hit"), ("被刺中", "hit"), ("命中", "hit"),
             ("格挡", "parry_high"), ("架住", "parry_high"), ("挡", "parry_high"), ("低头", "duck"), ("矮身", "duck"),
             ("下蹲", "duck"), ("后撤", "dodge_back"), ("闪开", "dodge_back"), ("闪", "dodge_back")]
DEFENSE_ZH = {"parry_high": "格挡", "parry_mid": "格挡", "duck": "低头躲过", "dodge_back": "后撤闪开", "hit": "中招", "down": "倒地"}
FIGHT_HELP = ("可以这样写：「刺客高劈，主角格挡」。出招：高劈 / 横扫 / 直刺 / 踢；应对：格挡 / 低头 / 后撤 / 中招 / 倒地。"
              "其他：「主角走进来」「两人对峙 1.2 秒」「主角踢翻桌子」「停顿 0.4 秒」「闪电照亮这一击」")
DEFAULT_NAMES = {"hero": "主角", "assassin": "刺客", "runner": "逃车", "police": "警车", "truck": "卡车", "bus": "公交车",
                 "slowcar": "慢车"}


def _secs(text, default):
    m = re.search(r"(\d+(?:\.\d+)?)\s*秒", text)
    return float(m.group(1)) if m else default


def _who(text, names):
    hits = sorted((text.find(n), fid) for fid, n in names.items() if n and text.find(n) >= 0)
    return [fid for _, fid in hits]


def fight_text(kind, p, names):
    n = lambda fid: names.get(fid, fid)  # noqa: E731
    if kind == "walk":
        return f"{n(p['who'])}走进来"
    if kind == "standoff":
        return f"两人对峙 {p.get('dur', 1.0):g} 秒"
    if kind == "pause":
        return f"停顿 {p.get('dur', 0.5):g} 秒"
    if kind == "kick_table":
        return f"{n(p['who'])}踢翻桌子"
    if kind == "event":
        return "闪电照亮这一击"
    if kind == "exchange":
        d = p.get("defender") or next((f for f in names if f != p["attacker"] and f in ("hero", "assassin")), "")
        return f"{n(p['attacker'])}{ATTACK_ZH[p['attack']]}，{n(d)}{DEFENSE_ZH[p['defense']]}"
    return kind


def fight_parse(text, names, fighters, prev=None):
    """-> (kind, params) or raises ValueError(plain message). prev = the card's old params (hidden geometry is kept)."""
    t = text.strip()
    old = dict((prev or {}).get("params", {})) if prev else {}
    who = [w for w in _who(t, names) if w in fighters]
    if "桌" in t:
        if not who:
            raise ValueError(f"没看出是谁踢桌子。{FIGHT_HELP}")
        return "kick_table", {**{k: v for k, v in old.items() if k == "table"}, "who": who[0], "table": old.get("table", "Table6")}
    if "对峙" in t:
        return "standoff", {**({"id": old["id"]} if "id" in old else {}), "dur": _secs(t, old.get("dur", 1.2))}
    if "停" in t or "顿" in t:
        return "pause", {"dur": _secs(t, old.get("dur", 0.4))}
    if "闪电" in t or "雷" in t:
        ev = old.get("event") or {"id": "lightning", "dur": 14, "pulses": [[0, 1], [2, 0.1], [6, 1], [14, 0]], "channel": "flash",
                                  "kind": "light", "subject": "Win1_V3"}
        return "event", {"offset": old.get("offset", -2), "event": ev}
    att = next((v for w, v in ATTACK_W if w in t), None)
    if ("走" in t or "进" in t) and not att:
        if not who:
            raise ValueError(f"没看出是谁走进来。{FIGHT_HELP}")
        return "walk", {**({"id": old["id"]} if "id" in old else {}), "who": who[0], "to": old.get("to", [0.6, 1.9])}
    # exchange: the attack word decides the attacker (the name just before it), the rest is the defence
    if not att:
        raise ValueError(f"没看出是什么招式。{FIGHT_HELP}")
    aw = next(w for w, v in ATTACK_W if w in t)
    head, tail = t.split(aw, 1)
    a_who = [w for w in _who(head, names) if w in fighters]
    attacker = a_who[-1] if a_who else (who[0] if who else None)
    if not attacker:
        raise ValueError(f"没看出是谁出招。{FIGHT_HELP}")
    dfn = next((v for w, v in DEFENSE_W if w in tail), None)
    if not dfn:
        raise ValueError(f"没看出对方怎么应对（格挡 / 低头 / 后撤 / 中招 / 倒地）。{FIGHT_HELP}")
    p = {k: v for k, v in old.items() if k in ("label", "circle", "push")}
    p.update(attacker=attacker, attack=att, defense=dfn)
    return "exchange", p


def fight_derive(spec, names):
    cards = []
    for i, b in enumerate(spec["phrase"]):
        kind = b["type"]
        params = {k: v for k, v in b.items() if k not in ("type", "rhythm")}
        if kind == "event":
            params.pop("at", None)
        cards.append({"kind": kind, "params": params, "tempo": TEMPO_ZH.get(b.get("rhythm", "normal"), "中"),
                      "text": fight_text(kind, params, names)})
    return cards


def fight_spec(cards, spec):
    phrase, n_ex, last_contact = [], 0, None
    for c in cards:
        b = {"type": c["kind"], **{k: v for k, v in c["params"].items()}}
        if c["kind"] in ("exchange", "kick_table"):
            n_ex += 1
            b["rhythm"] = TEMPO[c.get("tempo", "中")]
            last_contact = "table_kick" if c["kind"] == "kick_table" else f"x{n_ex}_contact"
        if c["kind"] == "event":
            if not last_contact:
                raise ValueError("「闪电」要跟在某一次交手后面")
            b["at"] = last_contact
        phrase.append(b)
    return {**spec, "phrase": phrase}


def fight_slowmo(cards):
    out, n_ex = [], 0
    for c in cards:
        if c["kind"] in ("exchange", "kick_table"):
            n_ex += 1
            if c.get("climax"):
                out.append("table_kick" if c["kind"] == "kick_table" else f"x{n_ex}_contact")
    return out


# ---------------------------------------------------------------------------------------------------------------------
# chases on a road grid
# ---------------------------------------------------------------------------------------------------------------------
LANE = 1.8
CHASE_HELP = ("可以这样写：「下个路口右转」「直行过路口，卡车从左边横穿，擦身而过」「逆行超过前面的慢车」「直行穿过路口」。")
VEH_W = [("公交", "bus"), ("卡车", "truck"), ("货车", "truck"), ("轿车", "car"), ("小车", "car")]


def right_of(h):
    return (-h[1], h[0])


def left_of(h):
    return (h[1], -h[0])


class Grid:
    """Streets from scene['roads']: long in z = avenue at x, long in x = cross street at z."""

    def __init__(self, scene):
        self.streets = []
        for rid, R in scene.get("roads", {}).items():
            (x0, x1), (z0, z1) = R["x"], R["z"]
            if z1 - z0 >= x1 - x0:
                self.streets.append({"id": rid, "axis": "z", "c": (x0 + x1) / 2, "lo": z0, "hi": z1})
            else:
                self.streets.append({"id": rid, "axis": "x", "c": (z0 + z1) / 2, "lo": x0, "hi": x1})

    def on(self, p, h):
        """The street a vehicle at p heading h drives on."""
        ax = "z" if h[0] == 0 else "x"
        perp = p[0] if ax == "z" else p[1]
        best = min((s for s in self.streets if s["axis"] == ax), key=lambda s: abs(s["c"] - perp), default=None)
        return best

    def crossings(self, st):
        other = "x" if st["axis"] == "z" else "z"
        return sorted(s for s in ((o["c"], o["id"]) for o in self.streets if o["axis"] == other and o["lo"] <= st["c"] <= o["hi"])
                      if st["lo"] <= s[0] <= st["hi"])


def _unit(a, b):
    d = math.dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 1e-9 else (0.0, 0.0)


def _snap(h):
    return (0, 1 if h[1] > 0 else -1) if abs(h[1]) >= abs(h[0]) else (1 if h[0] > 0 else -1, 0)


def chase_text(kind, p, names):
    n = lambda vid: names.get(vid, vid)  # noqa: E731
    if kind == "start":
        return f"{n(p['runner'])}沿大道狂奔，{n(p['police'])}紧追"
    if kind == "turn":
        return f"下个路口{'左' if p['dir'] == 'L' else '右'}转"
    if kind == "near_miss":
        return f"直行过路口，{n(p['vid'])}从{'左' if p['side'] == 'L' else '右'}边横穿，擦身而过"
    if kind == "overtake":
        return f"逆行超过前面的{n(p['vid'])}"
    if kind == "straight":
        return "直行穿过路口"
    return kind


def chase_parse(text, names, prev=None):
    t = text.strip()
    old = dict((prev or {}).get("params", {})) if prev else {}
    if prev and prev.get("kind") == "start":
        return "start", old
    if "超" in t:
        vid = old.get("vid") or "slowcar"
        return "overtake", {**{k: v for k, v in old.items() if k in ("lead_in", "from", "shift", "hold", "color", "v0", "route", "start_s")}, "vid": vid}
    if "横穿" in t or "擦" in t:
        kind = next((v for w, v in VEH_W if w in t), None)
        if not kind:
            raise ValueError(f"没看出是什么车横穿（卡车 / 公交 / 轿车）。{CHASE_HELP}")
        side = "L" if "左" in t else "R"
        keep = {k: v for k, v in old.items() if k in ("vid", "color", "v0", "target_m", "route")} if old.get("kind_zh") == kind else {}
        return "near_miss", {"vid": keep.get("vid") or kind, "kind_zh": kind, "side": side,
                             **{k: v for k, v in keep.items() if k != "vid"}}
    if "掉头" in t:
        raise ValueError(f"暂时不支持掉头。{CHASE_HELP}")
    if "转" in t or "拐" in t:
        if "左" not in t and "右" not in t:
            raise ValueError(f"往左还是往右转？{CHASE_HELP}")
        return "turn", {"dir": "L" if "左" in t else "R"}
    if "直行" in t or "穿过" in t:
        return "straight", {}
    raise ValueError(f"没看懂这一拍。{CHASE_HELP}")


KIND_STYLE = {"truck": ("truck", "#7a6a50", 14), "bus": ("truck", "#3a6a8a", 12), "car": ("car", "#5a5f6a", 12)}


def chase_build(cards, scene, spec0=None):
    """Cards -> vehicles spec. Raises ValueError with a plain message when a beat does not fit the street grid."""
    g = Grid(scene)
    st = cards[0]["params"]
    p = tuple(st["start"])
    h = tuple(st["heading"])
    route = [list(p)]
    street = g.on(p, h)
    ax = 1 if h[0] == 0 else 0  # coordinate index that advances along the street
    sgn = h[ax]
    cursor, min_turn = p[ax], p[ax]
    V = {}
    runner, police = st["runner"], st["police"]
    used = set()

    def ahead(min_d, after):
        for c, cid in (g.crossings(street)[::-1] if sgn < 0 else g.crossings(street)):
            if (c - after) * sgn >= min_d:
                return c, cid
        return None, None

    for i, c in enumerate(cards[1:], 2):
        k, q = c["kind"], c["params"]
        if k == "turn":
            at, cid = ahead(15, max(cursor, min_turn) if sgn > 0 else min(cursor, min_turn))
            if at is None:
                raise ValueError(f"第 {i} 拍「{c.get('text', c['kind'])}」：前面没有路口了，可以删掉这一拍或改成别的方向")
            nh = left_of(h) if q["dir"] == "L" else right_of(h)
            new_st = next(s for s in g.streets if s["id"] == cid)
            # corner = the incoming lane line meets the outgoing lane line
            lane_new = at + LANE * right_of(nh)[ax]
            corner = list(p)
            corner[ax] = lane_new
            nax = 1 - ax
            room = (new_st["hi"] - corner[nax]) if nh[nax] > 0 else (corner[nax] - new_st["lo"])
            if room < 30:
                raise ValueError(f"第 {i} 拍「{c.get('text', c['kind'])}」：往{'左' if q['dir'] == 'L' else '右'}转就出了地图，换个方向试试")
            route.append([round(corner[0], 3), round(corner[1], 3)])
            c["_corner"] = route[-1]
            p, h, street, ax, sgn = tuple(corner), nh, new_st, nax, nh[nax]
            cursor = min_turn = p[ax]
        elif k in ("near_miss", "straight"):
            at, cid = ahead(20 if len(route) == 1 and cursor == route[0][ax] else 12, cursor)
            if at is None:
                raise ValueError(f"第 {i} 拍「{c.get('text', c['kind'])}」：前面没有路口了")
            cursor = at + 8 * sgn
            if k == "near_miss":
                kind, color, v0 = KIND_STYLE[q.get("kind_zh", "truck")]
                vid = q.get("vid") or q.get("kind_zh", "truck")
                while vid in used or vid in (runner, police):
                    vid += "2"
                used.add(vid)
                vh = right_of(h) if q["side"] == "L" else left_of(h)  # from the runner's left it drives to the right
                cs = next(s for s in g.streets if s["id"] == cid)
                lane = at + LANE * right_of(vh)[ax]
                a_, b_ = (cs["lo"] + 10, cs["hi"] - 10) if vh[1 - ax] > 0 else (cs["hi"] - 10, cs["lo"] + 10)
                pa, pb = [0.0, 0.0], [0.0, 0.0]
                pa[ax] = pb[ax] = round(lane, 3)
                pa[1 - ax], pb[1 - ax] = a_, b_
                r0 = q.get("route")
                kept = bool(r0 and abs(r0[0][ax] - lane) < 0.01 and (r0[1][1 - ax] - r0[0][1 - ax]) * vh[1 - ax] > 0)
                if kept:
                    pa, pb = r0[0], r0[1]  # back-inferred route still fits: keep it exactly
                hit = [0.0, 0.0]
                hit[ax], hit[1 - ax] = round(lane, 3), round(p[1 - ax], 3)
                V[vid] = {"kind": kind, "color": q.get("color", color), "route": [pa, pb], "v0": q.get("v0", v0),
                          "near_miss": [runner, police], **({"target_m": q["target_m"]} if "target_m" in q else {}),
                          **({} if kept else {"at": hit})}
                c["_vid"] = vid
        elif k == "overtake":
            lead, shift, hold = q.get("lead_in", 30.0), q.get("shift", 13.0), q.get("hold", 50.0)
            fr = q.get("from")
            if fr and abs(fr[1 - ax] - p[1 - ax]) < 0.01 and (fr[ax] - cursor) * sgn > 5:
                lead = abs(fr[ax] - cursor)  # back-inferred start of the overtake still fits here: keep it exactly
            end_lim = street["hi"] if sgn > 0 else street["lo"]
            if (end_lim - cursor) * sgn < lead + 2 * shift + hold + 30:
                raise ValueError(f"第 {i} 拍「{c.get('text', c['kind'])}」：这段路太短，不够逆行超车，放到更长的直道上")
            lat = 1 - ax
            here = p[lat]
            opp = here - 2 * LANE * right_of(h)[lat]
            pts = []
            for d, l in ((lead, here), (lead + shift, opp), (lead + shift + hold, opp), (lead + 2 * shift + hold, here)):
                pt = [0.0, 0.0]
                pt[ax] = round(cursor + d * sgn, 3)
                pt[lat] = round(l, 3)
                pts.append(pt)
            route += pts
            vid = q.get("vid") or "slowcar"
            mid = [(pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2]
            mid[lat] = here
            back, fwd = [0.0, 0.0], [0.0, 0.0]
            back[lat] = fwd[lat] = round(here, 3)
            back[ax] = round(pts[0][ax] - 40 * sgn, 3)
            fwd[ax] = round(end_lim - 10 * sgn, 3)
            if fr and q.get("route") and q.get("start_s") is not None and lead == abs(fr[ax] - cursor):
                V[vid] = {"kind": "car", "color": q.get("color"), "route": q["route"], "v0": q.get("v0", 6), "v_max": q.get("v0", 6),
                          "start_s": q["start_s"]}  # back-inferred and unchanged: keep it exactly
            else:
                V[vid] = {"kind": "car", "color": q.get("color", "#7a2b2b"), "route": [back, fwd], "v0": q.get("v0", 6),
                          "v_max": q.get("v0", 6), "meet": {"who": runner, "at": [round(mid[0], 3), round(mid[1], 3)]}}
            cursor = pts[1][ax]
            min_turn = pts[3][ax]
        else:
            raise ValueError(f"第 {i} 拍：未知类型 {k}")
    # run out to the end of the street
    end_lim = street["hi"] if sgn > 0 else street["lo"]
    out = list(p)
    out[ax] = st.get("run_out_to", end_lim - 10 * sgn) if st.get("run_out_to") is not None else end_lim - 10 * sgn
    if (out[ax] - max(cursor, min_turn) * (1 if sgn > 0 else 1)) * sgn < 30:
        out[ax] = end_lim - 10 * sgn
    route.append([round(out[0], 3), round(out[1], 3)])
    R = {k: st[k] for k in ("corner_r", "v0", "v_max", "grip_g", "accel", "brake") if k in st}
    tempo_v = {"快": 32, "中": 27, "慢": 22}
    if cards[0].get("tempo") and cards[0]["tempo"] != st.get("tempo0"):
        R["v_max"] = tempo_v[cards[0]["tempo"]]
    vehicles = {runner: {"kind": st.get("runner_kind", "car"), "color": st.get("runner_color", "#c8ccd4"), "route": route, **R},
                police: {"kind": "police", "color": st.get("police_color", "#eeeeee"), "follow": runner, "gap": st.get("gap", [[0, 2.0], [60, 2.0]])}}
    vehicles.update(V)
    out_spec = {"end_s": "auto", "axis": [runner, police], "vehicles": vehicles}
    # unchanged route: keep the hand-set story length
    if spec0 and st.get("end_s") and spec0["vehicles"].get(runner, {}).get("route") == route:
        out_spec["end_s"] = st["end_s"]
    return out_spec


def chase_derive(spec, scene, names):
    Vs = spec["vehicles"]
    runner, police = spec.get("axis", [None, None])[:2]
    R = Vs[runner]
    pts = [tuple(x) for x in R["route"]]
    pol = Vs.get(police, {})
    h0 = _snap(_unit(pts[0], pts[1]))
    start = {"runner": runner, "police": police, "start": list(pts[0]), "heading": list(h0), "end_s": spec.get("end_s"),
             "runner_color": R.get("color"), "runner_kind": R.get("kind", "car"), "police_color": pol.get("color"), "gap": pol.get("gap"),
             **{k: R[k] for k in ("corner_r", "v0", "v_max", "grip_g", "accel", "brake") if k in R}}
    start["tempo0"] = "快" if R.get("v_max", 28) >= 30 else "中" if R.get("v_max", 28) >= 25 else "慢"
    cards = [{"kind": "start", "params": start, "tempo": start["tempo0"]}]
    # walk the route: s along it for every beat, then sort
    beats, s_at, s = [], [0.0], 0.0
    for a, b in zip(pts, pts[1:]):
        s += math.dist(a, b)
        s_at.append(s)
    i = 1
    others = [v for v in Vs if v not in (runner, police) and "near_miss" not in Vs[v] and "follow" not in Vs[v]]
    while i < len(pts) - 1:
        hin, hout = _unit(pts[i - 1], pts[i]), _unit(pts[i], pts[i + 1])
        ang = math.degrees(math.atan2(hin[0] * hout[1] - hin[1] * hout[0], hin[0] * hout[0] + hin[1] * hout[1]))
        if abs(ang) > 60:
            hs = _snap(hin)
            d = "R" if _snap(hout) == right_of(hs) else "L"
            beats.append((s_at[i], {"kind": "turn", "params": {"dir": d}}))
            i += 1
        elif i + 3 < len(pts) and abs(ang) > 5:  # lane shift out, hold, shift back = an overtake in the oncoming lane
            hs = _snap(_unit(pts[i - 1], pts[i]))
            ax = 1 if hs[0] == 0 else 0
            q = {"from": list(pts[i]), "shift": round(abs(pts[i + 1][ax] - pts[i][ax]), 3),
                 "hold": round(abs(pts[i + 2][ax] - pts[i + 1][ax]), 3)}
            sc = next((v for v in others), None)
            if sc:
                q.update(vid=sc, color=Vs[sc].get("color"), v0=Vs[sc].get("v0", 6), route=Vs[sc].get("route"), start_s=Vs[sc].get("start_s"))
                others.remove(sc)
            beats.append((s_at[i], {"kind": "overtake", "params": q}))
            i += 3
        else:
            i += 1
    # crossing traffic: where its line meets the runner's path
    for vid, V in Vs.items():
        if "near_miss" not in V:
            continue
        a, b = [tuple(x) for x in V["route"][:2]]
        vh = _snap(_unit(a, b))
        best = None
        for j, (p, q) in enumerate(zip(pts, pts[1:])):
            for k in range(41):
                x = (p[0] + (q[0] - p[0]) * k / 40, p[1] + (q[1] - p[1]) * k / 40)
                dd = abs((x[0] - a[0]) * vh[1] - (x[1] - a[1]) * vh[0])
                if best is None or dd < best[0]:
                    best = (dd, s_at[j] + math.dist(p, x), _snap(_unit(p, q)))
        _, s_hit, hr = best
        side = "L" if vh == right_of(hr) else "R"
        kz = "bus" if vid.startswith("bus") else ("truck" if V.get("kind") == "truck" else "car")
        beats.append((s_hit, {"kind": "near_miss", "params": {"vid": vid, "kind_zh": kz, "side": side, "color": V.get("color"),
                                                               "v0": V.get("v0"), "route": V["route"], **({"target_m": V["target_m"]} if "target_m" in V else {})}}))
    beats.sort(key=lambda x: x[0])
    for _, c in beats:
        cards.append({**c, "tempo": "中"})
    last = list(pts[-1])
    start["run_out_to"] = last[0] if _snap(_unit(pts[-2], pts[-1]))[0] != 0 else last[1]
    for c in cards:
        c["text"] = chase_text(c["kind"], c["params"], names)
    return cards


# ---------------------------------------------------------------------------------------------------------------------
# common entry points
# ---------------------------------------------------------------------------------------------------------------------
def names_of(story):
    n = dict(DEFAULT_NAMES)
    n.update(story.get("names", {}))
    return n


def _ids(cards):
    for i, c in enumerate(cards, 1):
        c.setdefault("id", f"b{i:02d}")
        c.setdefault("locked", False)
        c.setdefault("climax", False)
        c.setdefault("source", "推断")
    return cards


def derive(story, scene, slow=()):
    names = names_of(story)
    if story["skill"] == "figures":
        cards = fight_derive(story["spec"], names)
        n_ex = 0
        for c in cards:  # slow-motion events chosen earlier mark their beats as climaxes
            if c["kind"] in ("exchange", "kick_table"):
                n_ex += 1
                c["climax"] = ("table_kick" if c["kind"] == "kick_table" else f"x{n_ex}_contact") in slow
    else:
        cards = chase_derive(story["spec"], scene, names)
    return _ids(cards)


def parse(story, card, text):
    names = names_of(story)
    if story["skill"] == "figures":
        kind, params = fight_parse(text, names, list(story["spec"]["fighters"]), card)
        return kind, params, fight_text(kind, params, names)
    kind, params = chase_parse(text, names, card)
    return kind, params, chase_text(kind, params, names)


def to_spec(story, scene, cards):
    if story["skill"] == "figures":
        return fight_spec(cards, story["spec"])
    return chase_build(cards, scene, story["spec"])


def slowmo(story, cards):
    if story["skill"] == "figures":
        return fight_slowmo(cards)
    return [f"near_miss_{c.get('_vid') or c['params'].get('vid')}" for c in cards if c["kind"] == "near_miss" and c.get("climax")]


# ---------------------------------------------------------------------------------------------------------------------
# one line -> beats (templates, no LLM)
# ---------------------------------------------------------------------------------------------------------------------
CN_NUM = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _count(text, words, default):
    for w in words:
        m = re.search(r"(\d+|[一两二三四五六七八九十])\s*(?:个|次|招|回合)?\s*" + w, text)
        if m:
            v = m.group(1)
            return int(v) if v.isdigit() else CN_NUM[v]
    return default


FIGHT_MOVES = [("slash_high", "parry_high", "快"), ("slash_side", "duck", "快"), ("thrust", "dodge_back", "慢"),
               ("slash_high", "parry_high", "中"), ("kick_front", "hit", "中"), ("slash_side", "parry_high", "快")]


def fight_variants(text, story):
    """Template rows in order of preference; the caller keeps the first one that bakes with no ✗."""
    for circle in (25, 0, -25, 45):
        for shift in (0, -1, 1, -2):
            for table in ("Table6", "Table5", "Table3", "Table2"):
                yield fight_from_idea(text, story, circle=circle, table_shift=shift, table=table)


def fight_from_idea(text, story, circle=25, table_shift=0, table="Table6"):
    names = names_of(story)
    fighters = list(story["spec"]["fighters"])
    hero = next((f for f in fighters if f == "hero"), fighters[0])
    foe = next(f for f in fighters if f != hero)
    n = max(2, min(9, _count(text, ["招", "回合", "次交手", "下"], 5)))
    first = foe if any(w in text for w in ("偷袭", "先出手", "伏击", "埋伏")) else hero
    cards = [{"kind": "walk", "params": {"id": "hero_enters", "who": hero, "to": [0.6, 1.9]}, "tempo": "中"},
             {"kind": "standoff", "params": {"id": "standoff", "dur": 1.2}, "tempo": "慢"}]
    want_table = any(w in text for w in ("桌", "掀"))
    finish = any(w in text for w in ("反杀", "击倒", "倒地", "杀", "制服", "一剑", "终结"))
    lightning = any(w in text for w in ("闪电", "雷"))
    slow = any(w in text for w in ("慢放", "慢动作", "高潮"))
    body = n - (1 if finish else 0)
    for k in range(body):
        a = first if k % 2 == 0 else (hero if first == foe else foe)
        att, dfn, tempo = FIGHT_MOVES[k % len(FIGHT_MOVES)]
        cards.append({"kind": "exchange", "params": {"attacker": a, "attack": att, "defense": dfn, **({"circle": circle} if k == 1 and circle else {})},
                      "tempo": tempo, "climax": slow and att == "thrust"})
        if want_table and k == max(0, min(body - 1, body // 2 + table_shift)):
            cards.append({"kind": "kick_table", "params": {"who": hero, "table": table}, "tempo": "中", "climax": slow})
    if finish:
        cards.append({"kind": "pause", "params": {"dur": 0.4}, "tempo": "中"})
        cards.append({"kind": "exchange", "params": {"attacker": hero, "attack": "thrust", "defense": "down", "label": "finishing blow"},
                      "tempo": "慢", "climax": True})
    if lightning:
        cards.append({"kind": "event", "params": {"offset": -2, "event": {"id": "lightning", "dur": 14, "pulses": [[0, 1], [2, 0.1], [6, 1], [14, 0]],
                                                                          "channel": "flash", "kind": "light", "subject": "Win1_V3"}}, "tempo": "中"})
    for c in cards:
        c["text"] = fight_text(c["kind"], c["params"], names)
    return cards


def chase_from_idea(text, story, scene, ok=None):
    """Turns / near-misses / overtakes read from the line; directions searched until the route fits the grid."""
    names = names_of(story)
    g = Grid(scene)
    av = min((s for s in g.streets if s["axis"] == "z"), key=lambda s: abs(s["c"]))
    start = {"runner": "runner", "police": "police", "start": [av["c"] - LANE, av["lo"] + 60], "heading": [0, 1], "corner_r": 14,
             "v0": 24, "v_max": 32, "grip_g": 1.05, "accel": 4.5, "brake": 8.5, "runner_color": "#c8ccd4", "police_color": "#eeeeee",
             "gap": [[0, 2.0], [60, 2.0]], "tempo0": "快"}
    turns = _count(text, ["个弯", "次弯", "道弯", "弯"], 2 if "弯" in text or "转" in text else 1)
    dirs = [("L" if ch == "左" else "R") for ch in re.findall(r"[左右](?=转|拐)", text)]
    crossers = []
    for w, k in VEH_W:
        if w in text and k not in [c[0] for c in crossers]:
            m = re.search(w + r".{0,6}?从?([左右])边", text) or re.search(r"([左右])边.{0,4}" + w, text)
            crossers.append((k, "L" if m and m.group(1) == "左" else "R"))
    overtake = any(w in text for w in ("逆行", "超车", "超过"))
    tempo = "慢" if "慢" in text and "慢车" not in text else "快"
    # skeleton: turns in order; the first crosser before the first turn, the rest after later turns; the overtake is tried
    # after every turn (and before the first) until the route fits the grid; free turn directions are searched too
    def skeleton(ot_slot):
        base, cr = [], list(crossers)
        if overtake and ot_slot == 0:
            base.append(("overtake", None))
        if cr:
            base.append(("near_miss", cr.pop(0)))
        for t in range(turns):
            base.append(("turn", t))
            if overtake and ot_slot == t + 1:
                base.append(("overtake", None))
            if cr and t >= turns - len(cr):
                base.append(("near_miss", cr.pop(0)))
        base += [("near_miss", x) for x in cr]
        return base
    free = [i for i in range(turns) if i >= len(dirs)]
    slots = [1, 2, 0, 3, 4][: turns + 1] if overtake else [None]
    for ot in slots:
        base = skeleton(ot)
        for combo in itertools.product("RL", repeat=len(free)):
            dd = list(dirs[:turns]) + list(combo)
            cards = [{"kind": "start", "params": dict(start), "tempo": tempo}]
            for k, v in base:
                if k == "turn":
                    cards.append({"kind": "turn", "params": {"dir": dd[v]}, "tempo": "中"})
                elif k == "overtake":
                    cards.append({"kind": "overtake", "params": {"vid": "slowcar"}, "tempo": "中"})
                else:
                    cards.append({"kind": "near_miss", "params": {"vid": v[0], "kind_zh": v[0], "side": v[1]}, "tempo": "中", "climax": True})
            try:
                chase_build([dict(c) for c in cards], scene)
            except ValueError:
                continue
            if ok is not None and not ok(cards):
                continue
            for c in cards:
                c["text"] = chase_text(c["kind"], c["params"], names)
            return cards
    raise ValueError(f"在这张地图上排不出「{text}」：弯太多或路太短，少拐几个弯试试")


def from_idea(text, story, scene, old=None, ok=None):
    """ok(cards) -> bool lets the caller reject template rows that do not bake (fights: furniture in the way)."""
    if story["skill"] == "figures":
        tried = 0
        for cards in fight_variants(text, story):
            tried += 1
            if ok is None or ok(cards):
                break
        else:
            raise ValueError(f"试了 {tried} 种排法都会撞到家具，少几招试试")
    else:
        cards = chase_from_idea(text, story, scene, ok)
    for c in cards:
        c["source"] = "模板"
    keep = [(i, c) for i, c in enumerate(old or []) if c.get("locked") or c.get("source") == "手改"]
    for i, c in keep:  # locked and hand-edited cards stay where they were
        cards.insert(min(i, len(cards)), c)
    for i, c in enumerate(cards, 1):
        c["id"] = f"b{i:02d}"
    return _ids(cards)


def beat_times(story, world, cards, scene=None):
    """Story frame of each card's key moment (None if it has none): contacts, holds, turns, near-misses, overtakes."""
    ev = {e["id"]: e["f"] for e in world["events"]}
    cards = [dict(c) for c in cards]
    if story["skill"] == "vehicles" and scene is not None:
        try:
            chase_build(cards, scene)  # learns each turn's corner and each crosser's vehicle id
        except ValueError:
            pass
    tr = world.get("vehicles", {}).get(world.get("axis", ["runner"])[0], {}).get("track")
    near = lambda pt: float(min(range(len(tr)), key=lambda i: (tr[i][0] - pt[0]) ** 2 + (tr[i][1] - pt[1]) ** 2))  # noqa: E731
    out, n_ex = [], 0
    for c in cards:
        k, q, f = c["kind"], c["params"], None
        if k in ("exchange", "kick_table"):
            n_ex += 1
            f = ev.get("table_kick" if k == "kick_table" else f"x{n_ex}_contact")
        elif k in ("walk", "standoff"):
            f = ev.get(q.get("id", ""))
        elif k == "start":
            f = 0.0
        elif k == "turn":
            f = near(c["_corner"]) if tr and c.get("_corner") else None
        elif k == "near_miss":
            f = ev.get(f"near_miss_{c.get('_vid') or q.get('vid')}")
        elif k == "overtake":
            if tr and q.get("from"):
                f = near(q["from"])
        if f is None and q.get("events"):
            # A hand-authored beat can span several named events. The next
            # beat starts after the final resolved event in this group.
            f = max((ev[key] for key in q["events"] if key in ev), default=None)
        out.append(f)
    return out
