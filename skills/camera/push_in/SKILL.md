# push_in — 推镜 push_in

**什么时候用**：强调、揭示、开场推向主角、插入镜头推向道具。

**参数**：subject (必填), from/to {fill, azimuth, elevation, screen_x}, focal_mm 24, side (给了则 azimuth 相对轴线)

**保证**：在构图空间插值（填充、角度、画面位置），不是在世界坐标插值，所以主体移动时也保持构图意图。

**局限 / 报告里会看到**：from/to 角度差太大时更像 orbit，请改用 orbit。
