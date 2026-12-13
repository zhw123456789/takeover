# fly — 飞行主体的机位（FPV 机身 / 跟飞 / 平滑航拍）

**什么时候用**：主体是按 3D 轨迹飞的（`skills/story/vehicles` 的 `flight`，比如 FPV 穿越机），或者需要一台平滑跟着动作走的高空/沙盘机。

**参数**：
- `mode: "body"`：相机装在主体机身上，带主体的全部姿态（俯仰 + 滚转），地平线跟着倾斜、翻滚。`offset` / `aim`（机身坐标：+Z 前，+X 左，+Y 上），`uptilt_deg`（FPV 相机上仰角，默认 25°），`focal_mm`（默认 14）。
- `mode: "trail"`：沿主体自己的飞行轨迹晚 `trail_s` 秒飞，高 `lift` 米，镜头对准主体当前位置（跟拍无人机，跟着穿缝）；`bank_follow`（0–1）跟随倾斜。
- `mode: "track"`：平滑跟随一个主体或多个主体的加权中心（`subjects`），`frame: "world"`（沙盘：朝向不变）或 `"heading"`（高空跟拍：跟着第一个主体的平滑航向），`offset`、`aim`、`smooth_s`。
- 通用：`focal_mm`、`roll`、`shake`。

**保证**：完全确定（纯 Python）；body 模式的滚转由机身 up 向量投影精确算出（`lens_roll`），和渲染端“沿镜头轴滚转”的约定一致。

**局限**：body 模式相机在主体包围盒里（编译器对 `fly` 的 subject 豁免碰撞，同 mount）。track 模式不避障，机位自己放高。
