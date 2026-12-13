# 镜头手法目录（给导演查、照着用）

名字和含义来自 [Motion Prompt](https://github.com/showheyohtaki/motion-prompt)（MIT，© 2026 Shohei Ohtaki；编号沿用它的），
每条后面是**在这个平台上怎么做**。每个 ✓ 都带一段完整、测过能编译的例子：

```bash
python3 tools/moves.py search dolly zoom      # 用几个词找
python3 tools/moves.py get 032               # 含义 + 做法 + 例子 JSON
python3 tools/moves.py list --pack camera2    # 一包一行一条
```

共 72 条：✓ 能直接用 68 · — 不适用 4（J / L 剪辑要声音，变形剪辑、蒙太奇不是单场景）。
层：`shot` 新建一个镜头 JSON；`fx` 加在任意镜头 JSON 的 `"fx"` 里；`time` 加在镜头 JSON 的 `"time"` 里；`light` 加在镜头 JSON 的 `"light"` 里（这个镜头的布光，灯跟着主体）；`story` 合并进 story.json（整片的光和质感，所有机位一致）；`style` 剪辑风格（`director.py style`）。

## 镜头运动、拍法、转场（一）（camera）

### Camera Movement

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 025 | Pan · 摇镜 | Pivot the camera left or right | ✓ `shot` | follow 的 pan 模式：机位停在原地，只转镜头跟主体 |
| 026 | Tilt · 俯仰摇 | Pivot the camera up or down | ✓ `shot` | fixed 加 pivot + look_to：机位钉住不动，看点从车上抬到楼顶（左右排开就是 pan） |
| 027 | Dolly in · 推轨推进 | Move the camera toward the subject | ✓ `shot` | push_in：机位真的往主体移，fill 从小到大（不是变焦） |
| 028 | Zoom in · 变焦推近 | Magnify with the lens (camera stays put) | ✓ `fx` | 任一镜头加 fx crash_zoom，dur_s 拉长到 1.5–3 s 就是慢变焦；amount 是焦距倍数（<1 拉远） |
| 029 | Tracking shot · 横移跟拍 | Move along with the subject | ✓ `shot` | follow 的 side 模式：和主体同速横移，主体在画面中间 |
| 030 | Orbit (Arc shot) · 环绕 | Circle around the subject | ✓ `shot` | orbit：绕主体走弧线，sweep 角度、cw/ccw；对峙、蓄势 |
| 031 | Crane up · 升降上升 | Lift the camera up | ✓ `shot` | rig 两个关键：机位从低处升高并往下看（主体坐标系，跟着车走） |
| 032 | Dolly zoom (Vertigo) · 滑动变焦 / 希区柯克变焦 | Subject stays, background warps | ✓ `fx` | fx dolly_zoom：机位沿视线后拉、焦距同比放大，看点大小不变、背景压过来（amount<1 反过来） |

### Shooting Style & Time

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 033 | Rack focus · 跟焦 / 移焦 | Shift focus between near and far | ✓ `fx` | fx rack_focus：焦点从一个主体换到另一个（渲染开景深） |
| 034 | Handheld · 手持 | A slight shake, as if the camera were held by hand | ✓ `fx` | fx handheld：整条镜头加手持晃动，amount 0.5 轻、1 正常、2 慌乱 |
| 035 | FPV drone shot · FPV 穿越机 | Fast, immersive fly-through | ✓ `shot` | path 贴地快速穿行 + bank 转弯侧倾；主体本身会飞（vehicles kind fpv）时用 fly mode body |
| 036 | Dutch angle · 荷兰角 / 斜角 | Tilt the frame diagonally | ✓ `style` | 剪辑风格 dutch：一段时间地平线倾斜；只要一条镜头歪就用 fx roll |
| 037 | Slow motion · 慢动作 | Play the action slower | ✓ `time` | 镜头加 time slow_mo（只这条）；跨切点保持同一速度用剪辑风格 speed_ramp |
| 038 | Speed ramp · 变速 / 速度坡度 | Change speed mid-shot | ✓ `style` | 剪辑风格 speed_ramp：事件前渐慢、事件后渐回，窗口里所有镜头同一速度 |
| 039 | Time-lapse · 延时摄影 | Compress hours into seconds | ✓ `time` | time slow_mo 的 factor 小于 1 就是快进：0.25 = 4 倍速，配 fixed 机位 |
| 040 | Freeze frame · 定格 | Pause the action for a beat | ✓ `time` | time slow_mo 的 hold：故事时间在 at 停住 hold 秒，再接着走（机位也停） |

### Transitions

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 041 | Jump cut · 跳切 | Same framing, skip ahead in time | ✓ `style` | 剪辑风格 cctv_jump：固定机位按节奏跳切；检查也会报你不想要的跳切 |
| 042 | Match cut · 匹配剪辑 | Cut on a matching shape or motion | ✓ `style` | 剪辑风格 match_cut：切点两边位置或运动方向对上 |
| 043 | Whip pan · 甩镜 | Fast pan blur into the next shot | ✓ `style` | 剪辑风格 whip_transition（切点藏在甩镜拖影里）；单条镜头里甩用 fx whip |
| 044 | Cross dissolve · 叠化 | Blend one shot into the next | ✓ `style` | 剪辑风格 transition kind dissolve：叠化，时间流逝；动作戏里少用 |
| 045 | Wipe · 划像 | A moving edge replaces the shot | ✓ `style` | 剪辑风格 transition kind wipe：划像，复古、风格化 |
| 046 | Smash cut · 硬切 / 猛切 | Abrupt cut to a contrasting scene | ✓ `style` | 剪辑风格 smash_cut：从静、远、慢猛切到快、近、响 |
| 047 | J-cut · J 剪辑（声音先入） | Next scene's audio starts first | — `none` | 白模没有声音轨；交给视频模型 / 后期时再做 |
| 048 | L-cut · L 剪辑（声音延后） | Previous scene's audio carries over | — `none` | 白模没有声音轨；交给视频模型 / 后期时再做 |

## 镜头运动、机位景别、剪辑（二）（camera2）

### Camera Movement

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 169 | Pedestal · 垂直升降 | Move the whole camera straight up or down | ✓ `shot` | rig：offset 和 aim 一起升高同样的米数，镜头朝向不变 |
| 170 | Barrel roll · 桶滚 / 翻转 | Roll the camera a full turn on its axis | ✓ `fx` | fx roll amount 360：绕镜头轴转一整圈回到水平 |
| 171 | Hyperlapse · 移动延时 | A time-lapse shot while the camera travels | ✓ `time` | 移动机位（follow / path）+ time slow_mo factor < 1：边走边快进 |
| 172 | Long take · 长镜头 / 一镜到底 | One continuous shot with no cuts | ✓ `style` | 剪辑风格 oner：一段不切，一台机沿航点或自动弧线飞完（镜头本身用 path） |
| 173 | Steadicam · 斯坦尼康 | Smooth, floating movement with no shake | ✓ `shot` | rig：跟着主体的地面点和平滑朝向，不颠；可以倒退走在前面 |
| 174 | Follow shot · 背后跟拍 | Follow behind the subject as they move | ✓ `shot` | follow 的 trail 模式：在主体身后几米跟着同一路线 |
| 175 | Locked-off shot · 固定机位 | Camera fixed; only the subject moves | ✓ `shot` | fixed：三脚架，一个像素都不动 |
| 176 | Fly-through · 穿越镜头 | Fly through an opening into the next space | ✓ `shot` | path：航点穿过窗、门、两车之间；编译器逐帧查离墙距离和穿墙 |

### Angles & Framing

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 177 | Low angle · 低机位仰拍 | Shoot from low down, looking up | ✓ `shot` | 任何跟拍机把高度压低、镜头往上看：follow height 0.3，或 rig 的 offset y 很小、aim 抬高 |
| 178 | High angle · 高机位俯拍 | Shoot from above, looking down | ✓ `shot` | 高处往下看：follow height 大，或 rig offset y 高、aim 在地面 |
| 179 | POV shot · 主观视角 | See through a character's eyes | ✓ `shot` | 司机视角 mount preset hood（人物用 face）；剪辑上用 pov_cut：谁在看 → 他看到的 → 回到他 |
| 180 | Over-the-shoulder · 过肩镜头 | Frame one person over another's shoulder | ✓ `shot` | moment 的 ots 模式（事件那一刻过肩）；整段稳定过肩用 mount preset shoulder + look_at + frame line |
| 181 | Bird's-eye view · 鸟瞰 / 正俯拍 | Straight down from directly overhead | ✓ `shot` | fixed 正下俯（不能拿来当分屏的一块：那算地图） |
| 182 | Deep focus · 深焦 | Near and far all in sharp focus | ✓ `none` | 默认：白模渲染没有景深，前后都清楚。要浅景深用 fx focus / rack_focus |
| 183 | Establishing shot · 交代镜头 / 全景 | A wide opening shot that shows the place | ✓ `shot` | master_wide：交代谁在哪；剪辑时每隔几段回一次 |
| 184 | Extreme close-up · 大特写 | Fill the frame with one small detail | ✓ `shot` | closeup 把 fill 调到 0.95 以上、焦距加长：只剩眼睛或手 |

### Transitions & Editing

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 185 | Insert shot · 插入镜头 | Cut in to a detail of the same scene | ✓ `style` | 剪辑风格 reaction_insert 插一个短镜头再切回；插道具近景就让它切 closeup / push_in 拍那个部件 |
| 186 | Morph cut · 变形剪辑 | Blend two takes so the join disappears | — `none` | 同一人两条素材之间的补帧，白模单一世界里不需要 |
| 187 | Fade to black · 淡出到黑 | The picture darkens to black | ✓ `style` | 剪辑风格 transition kind fade：片头淡入、片尾淡出、两镜之间过黑 |
| 188 | Iris out · 圈出 | A circle closes down to black | ✓ `style` | 剪辑风格 transition kind iris：圆圈收到一点再打开（可收在一个主体上） |
| 189 | Cutaway · 切出镜头 | Cut to something else, then back | ✓ `style` | 剪辑风格 reaction_insert：切到另一个人 / 旁观者，再回来 |
| 190 | Cross-cutting · 平行剪辑 / 交叉剪辑 | Alternate between two simultaneous scenes | ✓ `style` | 剪辑风格 cross_cut：两条线来回切，越切越短，交汇时合一 |
| 191 | Bullet time · 子弹时间 | Time stands still while the camera circles | ✓ `style` | 剪辑风格 bullet_time：冻结 → 环绕 / 下降 → 坡度回正常速度 |
| 192 | Montage · 蒙太奇 | A run of short shots condensing time | — `none` | 跨多天、多场景的蒙太奇；一个世界一条时间线里不适用 |

## 灯光、镜头效果、色调（photo）

### Lighting & time of day

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 097 | Backlighting · 逆光 | The light source sits behind the subject | ✓ `light` | 镜头 JSON 加 "light": back，灯在主体正后方偏上，给头和肩一圈光；夜戏配 story look 的 fog 会出光晕 |
| 098 | Rim light · 轮廓光 | A light from behind that outlines the subject's edge | ✓ `light` | 镜头 JSON 加 "light": rim，灯在主体斜后方（约 145°），沿轮廓勾一道亮边；side 选左右 |
| 099 | Silhouette · 剪影 | The subject shows as a black shape against a bright sky | ✓ `light` | 镜头 JSON 加 "light": silhouette，强灯在主体正后方朝镜头打，曝光自动 −1.5，主体压成黑影；夜戏加雾更明显 |
| 100 | Split lighting · 分割光 | Light from the side splits the face into lit and dark halves | ✓ `light` | 镜头 JSON 加 "light": split，灯在正侧面（90°）、几乎平打，脸一半亮一半暗 |
| 101 | Rembrandt lighting · 伦勃朗光 | High side light that leaves a lit triangle on the shadow cheek | ✓ `light` | 镜头 JSON 加 "light": key（或 rembrandt），灯在前侧 45°、高 40°，暗面脸颊留一块三角光；可再加 fill 补暗面 |
| 102 | Butterfly lighting · 蝴蝶光 | High frontal light that casts a butterfly shadow under the nose | ✓ `light` | 镜头 JSON 加 "light": butterfly，灯在镜头正上方，鼻下一块蝴蝶形阴影 |
| 103 | Golden hour · 黄金时刻 | The low, warm light just after sunrise or before sunset | ✓ `story` | story.json 加 "light": {"preset": "golden_hour"}：太阳 7° 低角度暖光、长影子，所有机位同一个太阳；sun_az 定太阳方位（让它顺着街道才照得进来） |
| 104 | Blue hour · 蓝调时刻 | The time after sunset or before sunrise when the sky turns deep blue | ✓ `story` | story.json 加 "light": {"preset": "blue_hour"}：日落后蓝色天光，街灯等实景灯保持暖色全亮 |

### Lens & camera effects

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 105 | Bokeh · 焦外虚化 / 浅景深 | Out-of-focus points of light melt into soft discs | ✓ `fx` | fx focus：整条镜头焦点锁在一个主体上，fstop 小 = 背景虚得多 |
| 106 | Tilt-shift · 移轴 | Blur top and bottom so a real scene looks like a miniature | ✓ `style` | 剪辑风格 grade 的 tilt_shift：上下两条虚、中间一条清楚，再加饱和度，像微缩模型；配高处俯拍的 fixed 机位 |
| 107 | Long exposure · 长曝光 | Keep the shutter open long so moving lights become lines | ✓ `story` | story.json 的 "look" 加 "motion_blur"（快门，2–4 拉出车灯拖线）；配固定机位，只有动的东西拖影 |
| 108 | Panning shot · 追拍 / 摇摄 | Follow a moving subject so only the background streaks | ✓ `shot` | 构图用 follow side（主体清楚、背景横扫）；运动模糊写进视频模型 prompt |
| 109 | Lens flare · 镜头光晕 | Rings and spots of light from a bright source in the lens | ✓ `story` | story.json 的 "look" 加 "flare": "streaks"（星芒）或 "ghosts"（镜头内反射光斑），只在最亮的灯上出现 |
| 110 | Fisheye lens · 鱼眼 | Ultra-wide lens that bulges the centre and bends straight lines | ✓ `style` | 剪辑风格 grade 的 fisheye：后期桶形畸变（EEVEE 没有鱼眼镜头）；配 14 mm 左右的短焦近拍才像，焦距 > 24 mm 会给 ⚠ |
| 111 | Chromatic aberration · 色差 | Red and blue-violet colour fringes along high-contrast edges | ✓ `style` | 剪辑风格 grade 的 aberration：画面边缘的亮处出红蓝错位，中心不变；0.8–1 更明显 |
| 112 | Vignette · 暗角 | The corners darken and draw the eye to the centre | ✓ `style` | 剪辑风格 grade 的 vignette：四角压暗，视线收到中间 |

### Tones & finishing looks

| # | 名字 | 是什么 | 这里 | 怎么做 |
|---|---|---|---|---|
| 113 | High-key · 高调 | A bright, white-toned image with very light shadows | ✓ `story` | story.json 加 "light": {"preset": "high_key"}：天光很亮、柔、低反差，整片偏亮；后期可再加 grade high_key |
| 114 | Low-key · 低调 | A dark image where only the lit parts stand out | ✓ `story` | story.json 加 "light": {"preset": "low_key"}：环境光压到 1/5、高反差，再给主角镜头加 key / rim 把脸和轮廓挑出来 |
| 115 | Black and white · 黑白 | Remove colour and show brightness only | ✓ `style` | 剪辑风格 grade 的 look bw；可以用 from / to 只让一段变黑白（闪回、冲击瞬间） |
| 116 | Duotone · 双色调 | Show the image in two colours, one for darks and one for lights | ✓ `style` | 剪辑风格 grade 的 look duotone：暗部一种颜色、亮部一种颜色（colors 两个） |
| 117 | Teal and orange · 青橙色调 | Pushes shadows to teal and skin and highlights to orange | ✓ `style` | 剪辑风格 grade 的 look teal_orange：暗部偏青、肤色和灯偏橙，商业动作片的调子；常和 grain、vignette 一起用 |
| 118 | Film grain · 胶片颗粒 | Fine, film-like grain over the image | ✓ `style` | 剪辑风格 grade 的 grain：按帧变化的胶片颗粒，中间调最明显 |
| 119 | Light leak · 漏光 | Red-orange glow as if light leaked onto the film | ✓ `style` | 剪辑风格 grade 的 light_leak：从画面一边漏进一团暖光并随时间漂移；在冷色或青橙调上最明显 |
| 120 | Double exposure · 二重曝光 | Two photos layered into one frame | ✓ `style` | 剪辑风格 transition 的 kind double：两个镜头按固定比例 mix 叠在一起一段时间；with 指定叠哪个镜头（同一故事时刻） |
