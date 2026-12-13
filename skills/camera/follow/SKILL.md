# follow — 跟拍 follow

**什么时候用**：主体在移动：人物冲过去、车在路上。

**参数**：subject (必填), mode lead|trail|side|pan|ahead, distance 3.5 (车辆放大), height 1.6, focal_mm 35, side, smooth_s 1.0, ahead 10（ahead 模式：机位钉在主体前方多少米）, wipe_by（允许从镜头前扫过的主体，例如擦身而过的卡车：算“前景划过”，不算被挡）

**保证**：lead 在前方倒退、trail 在后、side 平行、pan 机位固定只转向（最稳、最易读）。候选搜索会考虑转速，转得太快的方案被淘汰。

**局限 / 报告里会看到**：主体急转弯时 lead/side 会甩；报告里的 camera turn 会提示，换 pan。

**0.3**：ahead 模式会再试更远/更近的落点；新增 wipe_by；被停着的车/矮墙挡住时，先试把同一机位抬高 2.5 m，再换模式。
