---
name: oner
kind: edit
version: "0.1"
description: 一镜到底：一段时间内不切，一台机沿航点飞（camera/path）。可手给航点，也可让它自动绕主体飞一段弧线。
---

# oner（一镜到底）

**什么时候用**：要让观众一口气跟完一段：追车从巷口一路跟到路口、打斗一连串过招不切、开场从屋顶穿窗进到人物。

**为什么好**：不切就没有剪辑的保护：观众相信这是真实连续的时间和空间，紧张感来自'不能停'。

**常见错误**
- 长镜头里没事发生：长不等于好，要有调度（主体进出、景别变化）。
- 路径贴墙太近、穿模（检查会 ✗）。
- 超过 10 s：V2V 单段生成要分段。

**参数**
- `range`（[起, 止]，默认整个故事）：这一镜覆盖的故事范围，帧号或事件。
- `points`（可不写）：航点 `[[秒, x, y, z], ...]`。**注意这里的数字是故事秒**（直接交给 path skill），也可以写 `"event:..."` / `"f120"`。
- `aims`（可不写）：朝向 `[[秒, 目标], ...]`，目标 = `[x,y,z]` / `"ahead"` / `"runner"` / `"hero.head"` / `"pair:runner,police"`。不写 = 一直看轴线上的两个主体。
- 不写 `points` 时自动弧线：`radius`（米，默认 3）、`height`（米，默认 1.7）、`turns`（绕几圈，默认 0.35），起点选离墙最远的方向。
- `focal`（mm，默认 24）、`bank`（0–1，转弯侧倾）、`clearance_m`（默认 0.3 m）、`outside_ok`（室外 / 穿窗时设 true）、`max_speed`（m/s，默认 16）。

**例子**（追车：从开场到卡车擦身而过，高处跟一段弧线）
```json
{"style": "oner", "range": [0, "event:near_miss_truck+1s"], "radius": 9, "height": 4, "turns": 0.25, "outside_ok": true}
```
手给航点的写法见 `projects/demo_oner/make_shots.py` 的 `ONER`。

**做法**：写一个 `S<n>_oner`（camera skill `path`），把 range 内的剪辑换成这一段。

**检查**：range 内只有这一个镜头（被后面的风格切开会 ✗）；path skill 自己的离墙距离、穿墙检查；range 内的关键接触有没有拍到。超过 10 s 会有 V2V 单段时长 ⚠。
