---
name: cctv_jump
kind: edit
version: "0.1"
description: 监控跳切：只通过几台固定的监控机看这一段，按固定节奏在机位间跳切，画面带监控质感和时间码 HUD。
---

# cctv_jump（监控跳切）

**什么时候用**：冷开场、"事后调监控"的视角、追车里交通摄像头拍到的片段。跳切是故意的，剪辑检查里这类跳切只记 ℹ。

**为什么好**：监控画面冷、远、无人操作，给人'这是真实记录'的感觉；跳切和时间码让观众意识到时间在流逝。

**常见错误**
- 监控机拍得太好看（太近、会动）：就不像监控了。
- 跳得太快看不清发生什么：每路至少 0.6 s。
- 和电影机位混剪没有过渡：最好在一个事件上破框回到电影画面（event_sync_cut / bullet_time）。

**参数**
- `range`（[起, 止]，默认整个故事）。
- `cams`：2–6 的数字（自动放机位：室内放在天花板下的角落；室外放在街边高处，离楼 ≥ 0.8 m、能看到动作），或手给列表 `[{"cam": [x,y,z], "look": [x,y,z], "label": "CAM 01 · 路口"}, ...]`。
- `every_s`（故事秒，默认 1.0）：多久跳一次。
- `focal`（mm，默认 17）。
- `clock`（`"HH:MM:SS"`，默认 `"23:41:07"`）、`date`：HUD 上的时间和日期。

**例子**（追车：逃车拐弯那一段改成三台交通摄像头）
```json
{"style": "cctv_jump", "range": ["event:runner_turn1-1s", "event:police_turn1+1s"], "cams": 3, "every_s": 1.2, "clock": "02:13:40"}
```

**做法**（抽自 demo_cctv / demo_cctv2）：每台机一个 `S<n>_cctv_<k>`（camera skill `fixed`），range 内按 `every_s` 轮流切。每段带 `"style": "cctv_jump"` 和 `"hud"`，预览时用 `tools/demo_cctv.py` 的 `cctv_look`（低饱和、扫描线、噪点、暗角）+ `hud`（机名、日期时间、帧计数、REC）。

**检查**：range 内是否全是监控画面、相邻两段是否换了机、跳切间隔、每段有 HUD、机位有没有撞进楼里（✗，并提示手给 cams）、谁被柱子挡住（ℹ）。
