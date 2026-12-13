# path（路径机位 / 一镜到底）

一台机沿手给的航点飞一条平滑样条：掠过屋顶、穿窗、贴着演员、推进一幅画。航点和朝向分成两张表。

- `points`：`[[时间, x, y, z], ...]`，机器在这个时间**正好**经过这个点。时间 = 故事秒数，或 `"event:x3_contact-0.4s"`、`"f120"`。
- `aims`：`[[时间, 目标(, {lead_s})], ...]`，两个关键之间镜头方向平滑转（球面插值 + smoothstep）。目标：`[x, y, z]`、`"ahead"`（沿路径往前看 `ahead_s` 秒）、
  人物/部件（`hero`、`hero.tip`、`assassin.chest`）、`pair:a,b`、物体或组 id。人物目标在 `aim_smooth_s` 窗口里平均，挥手不会让镜头抖。
- `focal_mm`：数值或 `[[时间, mm], ...]`；`roll`：`[[时间, 度], ...]`；`bank`（0–1）：像无人机一样转弯时侧倾（按横向加速度算协调转弯角 × bank，上限 `bank_max_deg`）。
- 几何：向心 Catmull–Rom（点挨得近也不打结、不出尖角）；时间：时间→弧长用单调三次插值（Fritsch–Carlson），机器不会倒退，速度连续。
- 检查（写进 report）：`clearance_m`（默认 0.3 m）——逐帧量机器到所有几何的最近距离：静态布景（墙、屋顶、窗框、家具，含地面）、
  铰链道具（翻倒的桌子，按旋转后的盒子算）、人体（躯干盒）、刀身（手到刀尖的线段）；低于阈值 ✗。另外逐帧检查相邻两帧之间的线段有没有穿过任何盒子（高速穿薄墙）✗。
  并给出各类最近距离、路径总长、最低/最高速度（ℹ）。
- `clearance(world, frames)` 可以直接 import，用来写 numbers。
- 一镜到底通常在室外：shot 里加 `"outside_ok": true`，并按需要调高 `max_speed` / `max_turn`。

示例：`projects/demo_oner/make_shots.py` 的 `ONER`。测试：`tests/run_all.py` 的 `t_oner`。
