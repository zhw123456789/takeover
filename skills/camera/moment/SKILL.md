# moment — 瞬间锁定 moment

**什么时候用**：任何事件的那一刻：命中、擦身而过、撞车、桌子翻倒。action（动作）镜头。

**参数**：at=event:<id> (必填), side, mode ots|profile, focal_mm 85, part, scale (车辆 ≈2.5)

**保证**：事件需有 subject（可有 actor）。有 actor 时从其肩后看向 subject（OTS）或侧面横看连线；长焦压缩空间让命中更重。肩别、距离、焦段自动搜索以保证 subject 不被挡、不越轴。

**局限 / 报告里会看到**：镜头是静止的；配合 time 层 slow_mo 用。没有 actor 的事件按 axis 方向侧拍。
