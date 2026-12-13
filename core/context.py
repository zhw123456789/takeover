"""Context packs: everything an LLM needs to act on ONE thing the director pointed at (select-then-ask, like
Lovable/v0/Cursor's "select element"). Same pack for every entry point, four scopes:

  project          the whole scene: all beats, the whole cut, every open issue
  beat:<id>        one beat card + its neighbours + the panels/shots it produced
  shot:<id>[@t]    one shot (+ the camera and who is where at screen frame t)
  seg:<n>          one cut in the edit (1-based): the segment, the ones before/after, the cut warnings

pack() returns {"md": markdown to paste into Claude Code / claude.ai, "data": the same as JSON}. Built from the
views studio already serves (project / board / beats), so it never disagrees with what the director sees.
"""
import json

from core import ops as OPS
from core import plain

KIND = {"figures": "客栈打斗", "vehicles": "城市追车"}

HOWTO = """## 你的任务
你在帮一位**不懂镜头语言的 AI 视频创作者**改一场预演（白模 3D，后面会拿去生成视频）。按“导演的要求”改，只动选中的部分，除非要求明确说整场。
- 只能用下面「可以用的操作」，不要写坐标、不要改文件；系统会照你的操作重算，并自动跑检查（越轴、跳切、穿墙、出画……）。
- 锁住（🔒）的节拍不能改。节拍文字要用节拍卡已有的说法（见「节拍写法」）。
- 拿不准时宁可少改一步；每一步都会在预览里给导演看，导演点“应用”才执行。

## 回答格式
先用一两句大白话说你打算怎么改、为什么（不要术语，必要时括号解释），然后给**一个** json 代码块：
```json
{"ops": [ ... ]}
```"""


def _ops_doc(scope_kind, story_skill):
    beat = """- 改节拍：`{"op":"text","id":"b03","text":"…"}`、`{"op":"tempo","id":"b03","value":"快|中|慢"}`、`{"op":"climax","id":"b03","value":true}`、
  `{"op":"insert","id":"b03","text":"…"}`（加在 b03 后面）、`{"op":"move","id":"b03","to":5}`（从 0 数）、`{"op":"remove","id":"b03"}`"""
    shot = """- 改镜头：`{"op":"shot","shot":"<镜头id>","do":"tight|loose|side|angle"}`（更紧 / 更松 / 换到轴线另一侧 / 换个角度），
  `{"op":"shot","shot":"<镜头id>","do":"slowmo","factor":3}`（慢放倍数，1 = 不慢放）"""
    cut = """- 改剪辑：`{"op":"swap","seg":4,"shot":"<镜头id>"}`（第 4 段换成另一个镜头，那个镜头要拍到这段时间）、
  `{"op":"pace","asl":1.4}`（整条平均每个镜头几秒，然后重剪）、`{"op":"recut"}`（重新自动粗剪）"""
    order = {"beat": [beat, shot, cut], "shot": [shot, cut, beat], "seg": [cut, shot, beat]}.get(scope_kind, [beat, cut, shot])
    return "## 可以用的操作\n" + "\n".join(order)


def _beat_line(i, c, t):
    flags = ("🔒" if c.get("locked") else "") + (" ⭐高潮" if c.get("climax") else "")
    return f"- `{c['id']}` 第 {i + 1} 拍 [{c.get('tempo', '中')}] 「{c['text']}」" + (f" · 故事 {t:.1f}s" if t is not None else "") + (f" {flags}" if flags else "")


def _seg_line(n, p):
    role = plain.ROLE.get(p.get("role"), p.get("role"))
    why = p["why_shot"] if p["why_shot"].startswith(role) else f"{role}：{p['why_shot']}"
    return f"- 第 {n} 段 `{p['shot']}` · 画面 {p.get('start_s', '?')}s 起，{p.get('screen_s', '?')}s · {why}；切点：{p['why_cut']}"


def _issues(flags):
    return [f"- {'✗' if f['level'] == '✗' else '⚠'} {f['what']}" + (f"（怎么改：{f['fix']}）" if f.get("fix") else "") + f"  `{f['raw']}`" for f in flags]


def pack(pid, scope, P, B, V, frame=None):
    """P = project(pid), B = board_view(pid), V = beats_view(pid); frame = screen frame index for shot scope."""
    kind, _, key = scope.partition(":")
    cards, times = B["cards"], B["times"]
    cast = P["figures"] + P["vehicles"]
    names = {k: v for k, v in (V.get("names") or {}).items() if k in cast}
    shots = {s["id"]: s for s in P["shots"]}
    panels = B["panels"]
    who = "、".join(f"{names.get(k, k)}（{k}）" for k in cast)
    md = [f"# 导演台上下文 · {B['title']}", "", HOWTO, "",
          "## 这场戏",
          f"- {KIND.get(V['skill'], V['skill'])}；角色：{who}；故事 {P['frames'] / P['fps']:.1f}s；成片 {B.get('total_s') or '?'}s，{len(panels)} 段，{len(shots)} 个候选镜头",
          f"- 当初的一句话：{V.get('idea') or '（无）'}",
          "- 节拍（从上到下就是故事顺序）："] + [_beat_line(i, c, times[i]) for i, c in enumerate(cards)]
    data = {"project": pid, "scope": scope, "title": B["title"], "skill": V["skill"], "names": names, "cards": cards, "beat_times": times}
    files = []

    if kind == "project":
        md += ["", "## 选中的：整场", "剪辑（按播放顺序）："] + [_seg_line(i + 1, p) for i, p in enumerate(panels)]
        iss = [f for p in panels for f in p["flags"]] + B["edit_checks"]
        md += ["", "## 现在的问题"] + (_issues(iss) or ["- 没有"])
        data.update(cut=panels, issues=iss)
    elif kind == "beat":
        i = next((j for j, c in enumerate(cards) if c["id"] == key), None)
        if i is None:
            raise ValueError(f"没有这张节拍卡：{key}")
        c = cards[i]
        mine = [(n + 1, p) for n, p in enumerate(panels) if p["beat"] == i]
        md += ["", f"## 选中的：第 {i + 1} 拍 `{c['id']}`", f"- 「{c['text']}」 类型 {c['kind']}，节奏 {c.get('tempo')}，来源 {c.get('source')}" + ("，已锁住" if c.get("locked") else ""),
               f"- 参数：`{json.dumps(c.get('params', {}), ensure_ascii=False)}`",
               f"- 前一拍：{cards[i - 1]['text'] if i else '（开头）'}；后一拍：{cards[i + 1]['text'] if i + 1 < len(cards) else '（结尾）'}",
               "- 这一拍在剪辑里的格子：" if mine else "- 这一拍在剪辑里还没有格子"] + [_seg_line(n, p) for n, p in mine]
        iss = [f for _, p in mine for f in p["flags"]]
        md += ["", "## 现在的问题"] + (_issues(iss) or ["- 没有"])
        files = [p["img"].lstrip("/") for _, p in mine if p["has_img"]]
        data.update(beat=c, index=i, panels=[p for _, p in mine], issues=iss)
    elif kind == "shot":
        sh = shots.get(key)
        if not sh or not sh["rep"]:
            raise ValueError(f"没有这个镜头：{key}")
        rep, spec = sh["rep"], sh["spec"]
        uses = [(n + 1, p) for n, p in enumerate(panels) if p["shot"] == key]
        md += ["", f"## 选中的：镜头 `{key}`",
               f"- {plain.ROLE.get(rep.get('role'), rep.get('role'))}镜头，属于「{rep.get('beat', '')}」，画面 {rep.get('duration')}s，故事帧 {rep.get('story')}",
               f"- 为什么这么拍：{sh['why']}",
               f"- 拍法（skill）：{spec.get('skill')}，参数 `{json.dumps(spec.get('args', {}), ensure_ascii=False)}`" + ("（导演手改过）" if spec.get("generated") is False else ""),
               f"- 时间效果：`{json.dumps(spec.get('time', []), ensure_ascii=False)}`",
               f"- 这个镜头里发生的事：" + ("；".join(f"{e['id']}@{e['screen_s']}s" for e in rep.get("events", [])) or "无"),
               ("- 用在剪辑的：" + "、".join(f"第 {n} 段" for n, _ in uses)) if uses else "- 现在没用在剪辑里（是备选）"]
        if uses:
            n = uses[0][0]
            md += ["- 它在剪辑里的前后："] + [_seg_line(m, panels[m - 1]) for m in (n - 1, n, n + 1) if 1 <= m <= len(panels)]
        if frame is not None:
            tr = json.loads((P["_pdir"] / "out" / key / "track.json").read_text())["frames"]
            fr = tr[max(0, min(int(frame), len(tr) - 1))]
            pos = {}
            for sid in P["figures"] + P["vehicles"]:
                m = fr.get("parts", {}).get(f"{sid}.pelvis") or fr.get("parts", {}).get(f"{sid}.body")
                if m:
                    pos[names.get(sid, sid)] = [round(m[9], 2), round(m[10], 2), round(m[11], 2)]
            md += [f"- 导演停在画面第 {frame} 帧（{int(frame) / P['fps']:.2f}s，故事帧 {fr['w']:.1f}）：摄影机 {[round(x, 2) for x in fr['cam']]} 看向 {[round(x, 2) for x in fr['look']]}，焦距 {fr['focal']}mm；人/车位置 {json.dumps(pos, ensure_ascii=False)}"]
            data["frame"] = {"i": int(frame), "w": fr["w"], "cam": fr["cam"], "look": fr["look"], "focal": fr["focal"], "subjects": pos}
        iss = sh["plain"]
        md += ["", "## 现在的问题"] + (_issues(iss) or ["- 没有"])
        files = [f"projects/{pid}/out/{key}/keys/{k}" for k in sh["keys"]]
        if not files and sh.get("thumbnail"):
            files = [sh["thumbnail"].lstrip("/")]
        others = [f"`{s['id']}`（{plain.ROLE.get(s['rep']['role'], s['rep']['role'])}，故事帧 {s['rep']['story']}）" for s in P["shots"] if s["rep"] and s["id"] != key
                  and s["rep"].get("story") and rep.get("story") and s["rep"]["story"][0] <= rep["story"][1] and s["rep"]["story"][1] >= rep["story"][0]]
        md += ["", "## 同一段时间里的其他候选镜头（swap 可用）", "、".join(others) or "无"]
        data.update(shot={"id": key, "spec": spec, "report": {k: rep.get(k) for k in ("role", "beat", "duration", "story", "events", "checks")}}, issues=iss, uses=[n for n, _ in uses])
    elif kind == "seg":
        n = int(key)
        if not 1 <= n <= len(panels):
            raise ValueError(f"剪辑里没有第 {n} 段")
        p = panels[n - 1]
        seg = P["timeline"]["segments"][n - 1]
        md += ["", f"## 选中的：剪辑第 {n} 段（从第 {n - 1} 段切进来的这一刀）" if n > 1 else "## 选中的：剪辑第 1 段（开场）"]
        md += [_seg_line(m, panels[m - 1]) for m in (n - 1, n, n + 1) if 1 <= m <= len(panels)]
        rel = [f for f in B["edit_checks"] if p["shot"] in f["raw"] or (n > 1 and panels[n - 2]["shot"] in f["raw"])]
        iss = p["flags"] + rel
        cands = [f"`{s['id']}`（{plain.ROLE.get(s['rep']['role'], s['rep']['role'])}）" for s in P["shots"] if s["rep"] and s["id"] != p["shot"]
                 and s["rep"]["story"][0] <= seg["in"] + 0.5 and s["rep"]["story"][1] >= seg["out"] - 0.5]
        md += ["", "## 现在的问题"] + (_issues(iss) or ["- 没有"]) + ["", "## 拍到了这一段时间、可以换上的镜头", "、".join(cands) or "无（只能改节拍或重剪）"]
        files = [p["img"].lstrip("/")] if p["has_img"] else []
        data.update(seg=n, segment=seg, panel=p, issues=iss, swap_candidates=[c.split("`")[1] for c in cands])
    else:
        raise ValueError(f"不认识的范围：{scope}")

    md += ["", _ops_doc(kind, V["skill"]), "", "## 节拍写法（改节拍文字时只能用这些说法）", V.get("help", "")]
    if files:
        md += ["", "## 画面（关键帧图片，在项目目录里，可以直接看）"] + [f"- {f}" for f in files[:6]]
    data["files"] = files
    data["ops_doc"] = OPS.__doc__
    return {"md": "\n".join(md), "data": data}
