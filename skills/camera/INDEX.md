# 镜头 skills（通用，跨场景）

按名字找镜头手法（摇、滑动变焦、跟焦、过肩、鸟瞰……）和可抄的例子：[../moves/INDEX.md](../moves/INDEX.md)，或 `python3 tools/director.py moves search <词>`。

每个 skill 回答一个导演问题，只在能跨多种场景使用时才存在（打斗、追车、对话都用同一套）。
所有 skill：输入 = 主体/事件 + 少量意图参数；输出 = 每帧机位；编译器统一检查可见性、穿模、速度、转速、时长、轴线。
时间写法：`event:<id>`、`event:<id>+12`（帧）、`event:<id>-0.5s`（秒）或帧号。

| skill | 用途 | 关键参数 |
|---|---|---|
| `master_wide` | 锚定全景 anchor wide：需要让观众知道谁在哪：段落开头、混乱之后、换场。剪辑时每隔几段切回一次。 | subjects (默认 world axis 两者) … |
| `two_shot` | 双人镜头 two-shot：两个主体的关系：对峙、过招、追车里前车与追车。intent（意图）镜头的默认选择。 | pair (默认 axis) … |
| `moment` | 瞬间锁定 moment：任何事件的那一刻：命中、擦身而过、撞车、桌子翻倒。action（动作）镜头。 | at=event:<id> (必填) … |
| `closeup` | 特写 closeup：反应镜头、插入镜头：被击中者的脸、看到某物的人、一辆车的车头。reaction 角色。 | who (必填) … |
| `orbit` | 环绕 orbit：对峙、紧张、蓄势：hold 类事件（站定、对视、停顿）。 | subjects … |
| `follow` | 跟拍 follow：主体在移动：人物冲过去、车在路上。 | subject (必填) … |
| `mount` | 车载机位 mount：固定在车上：车头看前路（hood）、挡风玻璃外看司机（bumper_back）、车门侧（door）、车尾追车（rear）；人物用 shoulder / face。 | subject (必填), preset |
| `push_in` | 推镜 push_in：强调、揭示、开场推向主角、插入镜头推向道具。 | subject (必填) … |

覆盖的惯例（tools/coverage.py 自动生成，人物和车辆通用）：每个关键事件 = intent（人物 two_shot / 车辆 hood mount）→ action（moment）→ reaction（人物 closeup / 车辆 bumper_back 看司机；没打中、擦身而过时给出手的一方）；主体奔向事件时加 run-up（人物 follow pan / 车辆 follow ahead，擦身而过的那辆车允许从镜头前扫过 wipe_by）；hold 事件加 orbit；拐弯加定点甩摇（2.5 秒内连续拐弯合成一条“swerve”，允许 100°/s）；铺底：主体移动 < 25 m 用 master_wide，否则用高空跟拍（交替 28° 和 68° 俯角，避免相邻两段跳切）。全部同一侧轴线；车辆的轴线 = 前车行进方向。
选项（--side、--slowmo）记在 `projects/<p>/coverage.json`，重跑不会丢。

时间层 skill：`slow_mo`（at, factor, before, after, ramp）——只改屏幕时间，不改故事。

路径机位 `path`（demo_oner 追加）：一镜到底 / 穿越式长镜头。航点表 `points` [[时间, x, y, z]] + 朝向表 `aims` [[时间, 目标]] → 向心 Catmull–Rom 样条 + 单调时间；`bank` 转弯侧倾；逐帧检查离几何体（墙、窗框、人、刀）≥ `clearance_m`（默认 0.3 m）和相邻帧穿墙，写进 report。见 [path/SKILL.md](path/SKILL.md)。

烘焙机位 `baked`（demo_rooftop 追加）：项目脚本已经逐帧算好的机位表 `frames` [[故事帧, cam, look, 焦距, roll]]，按故事帧线性插值、两端夹住。用于项目需要的特殊瞄准（例如两人胸口中点、屋顶上的抬升离地）而又不想改共享的 `path` skill。见 [baked/SKILL.md](baked/SKILL.md)。

## 镜头 fx（`core/camfx.py`，叠在任何镜头 skill 上）

shot JSON 加 `"fx": [...]`，按列表顺序叠在 skill 算出的每帧机位上；`at` 的写法同上（帧号 / `event:<id>` / `event:<id>+0.3s`）。不加 `fx` 时镜头完全不变。

| fx | 用途 | 例子 |
|---|---|---|
| `crash_zoom` | 急推 / 急拉焦距（`amount` < 1 是急拉），`back_s` 后推回 | `{"kind": "crash_zoom", "at": "event:x1_contact", "dur_s": 0.25, "amount": 2.2}` |
| `whip` | 甩摇：甩出 `amount`°，在 `at` 落回原构图（最大处在 at−dur，可在那里剪） | `{"kind": "whip", "at": "event:x1_contact", "dur_s": 0.3, "amount": 70}` |
| `roll` | 荷兰角：滚 `amount`°，`back_s` 后滚回 | `{"kind": "roll", "at": "event:standoff", "dur_s": 0.5, "amount": 14, "back_s": 0.8}` |
| `handheld` | 手持晃动，整个镜头（不要 `at`），跟故事时间走 | `{"kind": "handheld", "amount": 1.0, "seed": 0}` |
| `dolly_zoom` | 希区柯克变焦 Dolly zoom (Vertigo)：从 `at` 开始 `dur_s` 内，机位沿视线离开看点、焦距同比例变（smoothstep 1→`amount`，之后保持），看点大小不变、背景变形。`amount` > 1 后拉 + 推焦，< 1 前推 + 拉焦 | `{"kind": "dolly_zoom", "at": "event:standoff+2", "dur_s": 1.0, "amount": 2.0}` |
| `focus` | 浅景深 Bokeh / shallow depth of field：整个镜头焦点在一个主体上，按每帧机位算距离 | `{"kind": "focus", "on": "hero.head", "fstop": 2.0}` |
| `rack_focus` | 移焦 Rack focus：焦点在 `at` 前后 `dur_s` 内从 `from` 移到 `to` | `{"kind": "rack_focus", "from": "hero.head", "to": "assassin.head", "at": "event:standoff+14", "dur_s": 0.6, "fstop": 2.0}` |

- 主体写法：人物 id（默认胸口）、`人物.部件`（head、chest、hand_R……）、车辆 id、物体 / 组 id。
- 默认是深焦 Deep focus（全清晰）：只有加了 `focus` / `rack_focus` 的镜头，track 帧上才有 `"dof": {"focus_m", "fstop"}`，Blender 才开景深。`fstop` 越小越虚（人物近景 2.0 已经很明显；车、街景这种大尺度要 1.4 以下、长焦才看得出）。多个 `rack_focus` 按时间顺序写，可以 A → B → C 接力。
- report 会检查：焦点主体在移焦前后（`focus` 在开头、中间、结尾）是否在画面里，不在给 ⚠；`dolly_zoom` / `rack_focus` 的 `at` 不在镜头范围内给 ⚠；`dolly_zoom` 写一行 ℹ（距离和焦距的变化）。后拉撞墙由原有的穿模检查报 ✗。

## 布光（`core/lighting.py`，2026-12-12 新增）

白模也打光：灰模型最能看清光从哪来。两层，都是选用，不写就是场景自己的灯（和以前完全一样）。

**整片的光**：story.json 加 `"light"`，所有机位同一个太阳、同一片天，剪起来光是接得上的。

| preset | 效果 |
|---|---|
| `night` | 场景原样（默认） |
| `golden_hour` 黄金时刻 | 太阳 7° 低角度暖光、长影子；`sun_az` 定太阳方位，顺着街道才照得进来 |
| `blue_hour` 蓝调时刻 | 日落后蓝色天光，街灯等实景灯暖色全亮 |
| `day` 白天 | 太阳 55°，白光 |
| `high_key` 高调 | 天光亮而柔、低反差、整片偏亮 |
| `low_key` 低调 | 环境光压到 1/5、高反差；再用镜头布光把主角挑出来 |

`practicals` 调实景灯（街灯、灯笼）亮度倍数；`exposure` 改曝光。镜头质感放在 story.json 的 `"look"`：`"flare": "streaks"`（星芒）/ `"ghosts"`（镜头光斑）只出现在最亮的灯上；`"motion_blur": 2.5` 长曝光，车灯拉线（配固定机位）。

**单个镜头的布光**：shot JSON 加 `"light": [...]`，每盏灯是一只对准主体的聚光灯，位置按"主体 + 这个机位"算，跟着主体走。

| kind | 方位 / 高度 | 效果 | 例子 |
|---|---|---|---|
| `key` / `rembrandt` | 前侧 45° / 40° | 主光，暗面脸颊留三角光 | `{"kind": "key", "on": "hero.head"}` |
| `split` | 正侧 90° / 5° | 脸一半亮一半暗 | `{"kind": "split", "on": "hero.head", "side": "left"}` |
| `butterfly` | 镜头正上方 / 50° | 鼻下蝴蝶影 | `{"kind": "butterfly", "on": "hero.head"}` |
| `fill` | 另一侧 40° / 10°，0.35 倍 | 补暗面 | `{"kind": "fill", "on": "hero.head"}` |
| `rim` | 斜后 145° / 25° | 轮廓亮边 | `{"kind": "rim", "on": "runner", "side": "left"}` |
| `back` | 正后 180° / 35° | 头肩一圈光 | `{"kind": "back", "on": "assassin.head"}` |
| `silhouette` | 正后 180° / 8°，朝镜头打，曝光 −1.5 | 主体压成黑影（加雾更明显） | `{"kind": "silhouette", "on": "runner"}` |

- 方位从镜头量起：0° = 灯在镜头旁，90° = 主体侧面（`side` 选镜头的左 / 右），180° = 主体正后方。
- 参数：`power` 倍数、`color`、`dist_m`、`soft`（灯的半径，越大影子越软）、`az` / `el` 自定角度、`from` / `to`（只在这段亮）、`haze`（照亮雾的程度）、`hold`（默认 true：方向按镜头中段定好后不随机位转；false = 跟着机位转）。
- report 每盏灯写一行：实际方位、高度、距离、功率；灯在墙里或被墙挡住给 ⚠。剪辑检查 `[grammar] light`：同一个人的主光在相邻两刀之间从画面右边跳到左边给 ⚠。
