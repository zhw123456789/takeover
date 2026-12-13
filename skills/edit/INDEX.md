# 剪辑风格 skills（菜单）

按名字找剪辑手法（匹配剪辑、甩镜、叠化、圈出……）对应哪个风格：[../moves/INDEX.md](../moves/INDEX.md)，或 `python3 tools/director.py moves search <词>`。

导演在项目里写 `style.json`，或用命令行加：`python3 tools/director.py style projects/<p> '<json>'`（先校验，错了一句话告诉你怎么改）。
每个风格一个目录（`SKILL.md`：什么时候用、为什么好、常见错误、参数、追车例子；`skill.py`：展开 + 检查）。
按列表顺序生效，后面的风格在前面的结果上继续剪。建议顺序就是下表顺序：先剪辑语法，再特效，最后是 speed_ramp / dutch / letterbox / transition / grade 这类"整理"。`cut_on_action` 总是第一个。
时间写法：帧号，或 `event:<id>`、`event:<id>+12`（帧）、`event:<id>-0.5s`（秒）。（`oner` 的 `points`/`aims`、`pace_curve` 的 `points` 里数字是故事秒。）
不写 `style.json` 的项目完全不受影响。

## 剪辑语法（像剪辑师那样剪）

| 风格 | 什么时候用 | 关键参数 | 最小例子（追车，`projects/street_chase` 的事件和镜头名） |
|---|---|---|---|
| [`cut_on_action`](cut_on_action/SKILL.md) | 默认剪法：意图 → 接触前硬切进动作 → 反应，节拍间回全景 | pace, pre_frames | `{"style": "cut_on_action", "pace": 1.4}` |
| [`pace_curve`](pace_curve/SKILL.md) | 整片节奏：稳 → 加速 → 高潮前最短 → 高潮后喘气 | points [[秒, 平均镜头长]] | `{"style": "pace_curve", "points": [[0, 2.4], [6, 1.2], [9, 0.6], [10, 3.0]]}` |
| [`scale_ladder`](scale_ladder/SKILL.md) | 每段全 → 中 → 近推进（或反过来揭示），相邻不同景别 | order in/out, per | `{"style": "scale_ladder", "order": "in", "per": "beat"}` |
| [`cross_cut`](cross_cut/SKILL.md) | 平行剪辑：逃车 / 警车来回切，越切越短，交汇时合一 | lines, from, to, shorten | `{"style": "cross_cut", "lines": [["runner"], ["police"]], "from": 0, "to": "event:police_turn1", "start_s": 1.2, "shorten": 0.75}` |
| [`event_sync_cut`](event_sync_cut/SKILL.md) | 闪电、灯灭、撞击这种一帧事件正好落在切点上 | at, from, to | `{"style": "event_sync_cut", "at": "event:near_miss_truck"}` |
| [`match_cut`](match_cut/SKILL.md) | 切点两边主体位置 / 运动方向对得上，切"隐形" | at, from_shot, to_shot, match | `{"style": "match_cut", "at": "event:runner_turn1-0.5s", "from_shot": "M01_drone", "match": "direction", "subject": "runner"}` |
| [`smash_cut`](smash_cut/SKILL.md) | 从慢、静、远猛切到快、近、响 | at | `{"style": "smash_cut", "at": "event:near_miss_truck"}` |
| [`pov_cut`](pov_cut/SKILL.md) | 谁在看 → 他看到的 → 回到他 | who, target, at | `{"style": "pov_cut", "who": "police", "target": "runner", "at": "event:near_miss_truck-1s"}` |
| [`reaction_insert`](reaction_insert/SKILL.md) | 事件后切当事人 / 旁观者的反应，没有就自动生成 | after, who, len | `{"style": "reaction_insert", "after": "event:near_miss_truck", "who": "runner", "len": 0.7}` |
| [`whip_transition`](whip_transition/SKILL.md) | 甩出 / 甩入，切点藏在拖影里 | at, dir | `{"style": "whip_transition", "at": "event:runner_turn1", "dir": "right"}` |
| [`linger`](linger/SKILL.md) | 事件后不切，多停一拍让它落地 | after, hold_s | `{"style": "linger", "after": "event:near_miss_truck", "hold_s": 1.2}` |

## 特效段落

| 风格 | 什么时候用 | 关键参数 | 最小例子（追车） |
|---|---|---|---|
| [`cctv_jump`](cctv_jump/SKILL.md) | 监控 / 交通摄像头视角，固定机位按节奏跳切，带时间码 HUD | range, cams, every_s, clock | `{"style": "cctv_jump", "range": ["event:runner_turn1-1s", "event:police_turn1+1s"], "cams": 3}` |
| [`oner`](oner/SKILL.md) | 一段不切，一台机沿航点或自动弧线飞完 | range, points/aims 或 radius/height/turns | `{"style": "oner", "range": [0, "event:near_miss_truck+1s"], "radius": 9, "height": 4, "outside_ok": true}` |
| [`split`](split/SKILL.md) | 一个窗口里同一画面并列两个摄像机视角（左右 / 上下 / 画中画），同一故事帧，最多 2 块，窗口外单画面；窗口内可换机位；进出 4–6 帧推拉或硬切 | from, to, shots, switch, layout, labels, transition | `{"style": "split", "from": "event:near_miss_truck-1s", "to": "event:near_miss_truck+1s", "shots": [["R1_police_hood", "M01_drone"], ["near_miss_truck_3_react", "M01_drone"]], "switch": ["event:near_miss_truck"], "labels": [["POLICE CAR", "HELICOPTER"], ["DRIVER", "HELICOPTER"]]}` |
| [`bullet_time`](bullet_time/SKILL.md) | 全片最重要的一瞬：冻结 → 环绕/下降 → 坡度回正常速度 | at, move, sweep_deg, hold_s | `{"style": "bullet_time", "at": "event:near_miss_truck", "move": "orbit", "sweep_deg": 120}` |

## 整理（放在最后）

| 风格 | 什么时候用 | 关键参数 | 最小例子（追车） |
|---|---|---|---|
| [`speed_ramp`](speed_ramp/SKILL.md) | 事件前后渐慢再渐回，不停住 | at, factor, before, after | `{"style": "speed_ramp", "at": "event:near_miss_truck", "factor": 4}` |
| [`dutch`](dutch/SKILL.md) | 一段地平线倾斜：失控、不安 | from, to, deg | `{"style": "dutch", "from": "event:near_miss_truck-1s", "to": "event:near_miss_truck+1s", "deg": 12}` |
| [`letterbox`](letterbox/SKILL.md) | 2.39:1 电影遮幅，整片或从某处开始 | ratio, from, to | `{"style": "letterbox", "ratio": 2.39, "from": "event:near_miss_truck-2s"}` |
| [`transition`](transition/SKILL.md) | 一个切点上的转场：片头淡入 / 片尾淡出 / 经黑场（时间过去）、叠化（时间流逝、梦）、划像（风格化、复古）、圈出圈入（喜剧 / 默片式结尾）、二重曝光（两个画面按固定比例叠着停住，`kind: "double"`，可 `with` 叠第三个镜头）；吸到最近的切点，片长不变；动作切点上别用 | at, kind, frames, dir, center, mix, with | `{"style": "transition", "at": "event:police_turn1+1.5s", "kind": "dissolve", "frames": 12}` |
| [`grade`](grade/SKILL.md) | 调色和后期质感，在渲染出的成片帧上做：青橙、黑白、双色调、高调、低调，胶片颗粒、暗角、色差、漏光、鱼眼（配 ~14 mm 短焦）、移轴微缩；整片或 `from`/`to` 一段；不重剪 | look, amount, colors, grain, vignette, aberration, light_leak, fisheye, tilt_shift, saturation, from, to | `{"style": "grade", "look": "teal_orange", "amount": 0.8, "grain": 0.3, "vignette": 0.4}` |

`style.json` 的样子：
```json
{"styles": [
  {"style": "cut_on_action", "pace": 1.5},
  {"style": "split", "from": "event:near_miss_truck-1s", "to": "event:near_miss_truck",
   "shots": ["R1_police_hood", "M01_drone"], "layout": "lr", "labels": ["POLICE CAR", "HELICOPTER"]},
  {"style": "reaction_insert", "after": "event:near_miss_truck", "who": "runner"},
  {"style": "speed_ramp", "at": "event:near_miss_truck", "factor": 3},
  {"style": "letterbox", "ratio": 2.39, "from": "event:near_miss_truck-2s"}
]}
```

命令：`styles`（菜单）、`style <p> '<json>' [--replace|--reset]`（校验 + 写入 + 展开 + 检查）、`apply <p>`、`check <p>`（剪辑检查 + 风格检查 + 剪辑语法 `[grammar]`，语法只报 ⚠ 不报 ✗）、`preview <p>`（低清关键帧接触表 → `out/styles/contact_<风格>.png`）、`sample <p> --from .. --to ..`（这一段每一帧低清成片 → mp4 + 胶片条）。

`check` 里的剪辑语法读法（`[grammar]`）：节奏起伏（镜头长度的变化系数和趋势）、相邻两刀景别是否重复、动作点切的比例、每个关键事件后有没有反应镜头、多久回一次全景、越轴。
