"""Plain language for people who never learnt film grammar: why a shot is framed the way it is, why the editor cut
there, and what a warning means + what to do about it. Pure string mapping over the reports; nothing is decided here.

why_shot(spec, rep, names)  -> one sentence ("这里用过肩镜头，因为……")
why_cut(why_en)             -> the editor's reason, in Chinese
check(status, msg, names)   -> {"level", "what", "fix", "raw"}
"""
import re

ROLE = {"intent": "意图", "action": "动作", "reaction": "反应", "anchor": "全景", "orientation": "开场"}
NAMES = {"hero": "主角", "assassin": "刺客", "runner": "逃车", "police": "警车", "truck": "卡车", "bus": "公交车", "slowcar": "慢车"}


def n(x, names=None):
    names = names or NAMES
    base = x.split(".")[0]
    return names.get(base, NAMES.get(base, base))


def why_shot(spec, rep, names=None):
    sk, role, a = spec.get("skill"), spec.get("role") or rep.get("role"), spec.get("args", {})
    sid = spec.get("id", "")
    slow = next((t for t in spec.get("time", []) if t.get("skill") == "slow_mo"), None)
    tail = f"；这一下放慢 {slow['args'].get('factor', 4):g} 倍，让观众看清" if slow else ""
    if sk == "push_in":
        s = f"开场慢慢推近{n(a.get('subject', ''), names)}，先告诉观众这场戏的主角是谁、在哪儿"
    elif sk == "master_wide":
        s = "全景：把所有人和整个屋子放进画面，观众随时知道谁在哪儿，不会迷路"
    elif sk == "follow" and role == "anchor":
        s = ("高空俯拍：像地图一样看清整条路线和前后车的距离" if a.get("height", 0) >= 25
             else "无人机跟在车后上方：既有速度感，又能看清前后车的距离")
    elif sk == "follow" and sid.startswith("T_"):
        s = "机位固定在弯道外侧，镜头跟着车甩过去：转弯的离心感就靠这一下"
    elif sk == "follow" and "runup" in sid:
        s = "跟着冲过去：把速度和冲劲带进下一下"
    elif sk == "follow":
        mode = a.get("mode", "trail")
        s = {"ahead": "机位在车前面倒着拍：看得见司机和后面追来的车", "side": "贴着车侧面平行跟拍：速度感最强",
             "pan": "机位不动，镜头跟着车摇：车从身边呼啸而过"}.get(mode, "跟在后面拍：观众像坐在追车里")
    elif sk == "mount" and a.get("offset") is not None:
        x, y, z = a["offset"]
        place = "高位俯拍" if y >= 5 else "贴地跟拍" if y < 0.6 else "侧方跟拍" if abs(x) > abs(z) else "前方跟拍" if z > 0 else "后方跟拍"
        target = n(a.get("subject", ""), names)
        lens = a.get("focal_mm")
        s = f"{place} · 跟随 {target}" + (f" · {lens} mm" if lens else "")
    elif sk == "mount":
        p = a.get("preset", "hood")
        s = {"hood": "架在引擎盖上：看到车头冲向前方，最有速度感", "door": "架在车门边：能看到路面飞快后退",
             "rear": "从车后拍摄前方路线", "bumper_back": "从前保险杠回望驾驶位"}.get(p, "车载机位：有速度感")
    elif sk == "two_shot":
        s = "两个人都在画面里，左右站位清楚：先让观众看清谁要出手" if role == "intent" else "两人同框：整个交手一眼看全"
    elif sk == "moment" and "near_miss" in sid:
        s = "侧面低机位：看清两辆车之间只差一点点；在擦过前一瞬切进来，观众跟着倒吸一口气"
    elif sk == "moment":
        mode = a.get("mode", "ots")
        s = {"ots": "过肩镜头：从挨打一方的肩膀后面看出手的人，招式直冲观众", "profile": "侧面：出招和挡招在同一条线上，看得最清楚",
             "reverse": "反打：从出招一方的背后看过去，看到对方怎么接这一下"}.get(mode, "对准出手那一下")
        s += "；在出手前一瞬切进来（动作剪辑），观众的眼睛会跟着动作走"
    elif sk == "closeup":
        s = f"切到{n(a.get('subject', ''), names)}的近景：让这一下“落地”，观众看到后果" if role == "reaction" else "近景：看清表情"
    elif sk == "orbit":
        s = "绕着对峙的两个人慢慢转：时间被拉长，紧张感往上走"
    else:
        s = f"{ROLE.get(role, role)}镜头"
    return s + tail


CUT = [("opening", "开场：先交代谁、在哪儿"), ("anchor instead of", "换成全景：原来那一刀会跳切或越轴"),
       ("anchor: re-establish", "回到全景：太久没交代位置了，观众快迷路"), ("anchor: keep the geography", "全景：交代位置"),
       ("anchor between beats", "两拍之间回到全景，喘口气、交代位置"), ("anchor: the aftermath", "收尾的全景：看清结局"),
       ("hold", "对峙：先停住，让紧张感起来"), ("run-up", "冲过去：把冲劲带进下一拍"), ("intent", "出手前：先让观众看清谁要动手"),
       ("action", "出手那一瞬切进来：动作剪辑，眼睛跟着动作走"), ("reaction", "挨打的反应：让这一下落地"),
       ("the corner", "弯道：机位不动，让车甩过去"), ("coverage", "换个角度，避免一直一个机位")]


def why_cut(w, sid=""):
    out = next((zh for k, zh in CUT if w.startswith(k)), w)
    if "near_miss" in sid and w.startswith("action"):
        out = "擦身而过的一瞬切进来：眼睛跟着车走"
    elif "near_miss" in sid and w.startswith("reaction"):
        out = "擦过之后：看清差点撞上，再回到追逐"
    if "held through" in w:
        out += "（这一段拉长了：切开会太短或跳切）"
    if "starts earlier" in w:
        out += "（提前切入：避免太短或跳切）"
    return out


RULES = [
    (r"camera inside or within [\d.]+ m of (\S+)", lambda m, N: (f"摄影机穿进了 {m.group(1)} 里，画面会被挡死", "点「换个角度」或「更松」，让机位离开墙和家具")),
    (r"camera outside the set", lambda m, N: ("摄影机跑到场景外面去了", "点「更紧」或「换个角度」")),
    (r"(\S+) hidden behind ([^(]+)", lambda m, N: (f"{n(m.group(1), N)}被{m.group(2).strip()}挡住了，关键那一下看不见", "点「换个角度」，或换到轴线另一侧")),
    (r"(\S+) out of frame", lambda m, N: (f"{n(m.group(1), N)}出画了", "点「更松」把景别放大")),
    (r"crosses the line: (\S+) → (\S+)", lambda m, N: ("这一刀越轴了：前后两个镜头拍在两人连线的两侧，观众会觉得两个人突然换了左右",
                                                      "中间插一个全景过渡，或把其中一个镜头「换到轴线另一侧」")),
    (r"jump cut", lambda m, N: ("跳切：前后两个镜头角度和大小太像，切过去像画面抖了一下", "换一个角度差大一点（30° 以上）或景别不同的镜头")),
    (r"screen direction flips", lambda m, N: ("运动方向在画面上反了：上一个镜头往右跑，下一个往左跑，观众会以为掉头了", "中间加一个能看到转向的镜头，或换到同一侧拍")),
    (r"peak lateral ([\d.]+) g", lambda m, N: (f"过弯太猛（{m.group(1)} g），看起来像在漂移", "想更真实就把这一拍的节奏改成「慢」；动作片里保留也可以")),
    (r"peak longitudinal ([\d.]+) g", lambda m, N: (f"加速或刹车太猛（{m.group(1)} g）", "放慢这一段的速度")),
    (r"camera speed max ([\d.]+) m/s", lambda m, N: (f"摄影机移动太快（{float(m.group(1)) * 3.6:.0f} km/h），看着会晕", "点「更松」让机位离远一点")),
    (r"camera turn max (\d+)°/s", lambda m, N: (f"镜头摇得太快（每秒 {m.group(1)}°），看着会晕", "点「更松」或换成固定机位")),
    (r"cut uses flagged shots: \[(.*)\]", lambda m, N: (f"剪辑里用了还有小问题的镜头：{m.group(1)}", "点那个镜头看具体问题；不影响观感可以保留")),
    (r"screen duration ([\d.]+) s \(story [\d.]+ s; V2V clip limit (\d+) s\)", lambda m, N: (f"这个镜头在屏幕上 {m[1]} 秒，超过视频模型一次 {m[2]} 秒的估计上限",
                                                                               "只用剪辑里用到的那几段去生成，或换一个时长更长的模型")),
    (r"over the 10 s V2V clip limit", lambda m, N: ("这一段超过 10 秒，视频模型一次生成不了", "拆成两段，或中间插一个别的镜头")),
    (r"outside the shot", lambda m, N: ("剪辑用到了这个镜头没拍到的时间", "重新点「自动粗剪」")),
    (r"stands inside (\S+)", lambda m, N: (f"人物站进了 {m.group(1)} 里", "在前面加一拍「走过去」，或删掉一招让站位变一下")),
    (r"no clear (?:standing )?spot", lambda m, N: ("这一招周围没地方站（家具太挤）", "换一张桌子，或少一招")),
    (r"(\S+): hits (\S+)", lambda m, N: (f"{n(m.group(1), N)}撞上了 {m.group(2)}", "换个方向转弯，或换一条路")),
    (r"average shot length ([\d.]+) s \(target ([\d.]+) s\)", lambda m, N: (f"整条剪辑平均 {m.group(1)} 秒一个镜头，和你设的 {m.group(2)} 秒差得多",
                                                                         "现在的粗剪主要跟着动作切，快慢旋钮还拉不动它；可以在剪辑节拍页把快慢设回接近现在的数")),
    (r"leaves the road", lambda m, N: ("车开出了马路", "换个方向转弯")),
    (r"cannot cross between", lambda m, N: ("横穿的车找不到空当：两辆车离得太近", "把这一拍移到别的路口")),
    (r"near miss (\S+)↔(\S+): closest ([\d.]+) m", lambda m, N: (f"{n(m.group(1), N)}和{n(m.group(2), N)}擦身而过，最近 {m.group(3)} 米", "")),
]


def check(status, msg, names=None):
    for pat, fn in RULES:
        m = re.search(pat, msg)
        if m:
            what, fix = fn(m, names)
            return {"level": status, "what": what, "fix": fix, "raw": msg}
    return {"level": status, "what": msg, "fix": "", "raw": msg}
