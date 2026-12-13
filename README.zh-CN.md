<p align="center">
  <img src="docs/readme/takeover.jpg" width="100%" alt="TAKE//OVER">
</p>

<h1 align="center">走位排一次，机位随你换。</h1>

<p align="center">
  <b>给导演用的开源 3D 白模预演台</b><br>
  在一条时间线上排动作、摆机位、剪出整场戏。<br>
  你可以亲手拍，也可以让 AI 试一版，最后用哪一镜由你定。
</p>

<p align="center">
  <b><a href="https://github.com/zhw123456789/takeover/releases/download/v0.1.0-alpha.1/takeover-v0.1.0-alpha.1.zip">下载 ZIP</a></b> &nbsp; · &nbsp;
  <a href="#一分钟打开片场">一分钟打开片场</a> &nbsp; · &nbsp;
  <a href="skills/moves/INDEX.md">镜头手法库</a> &nbsp; · &nbsp;
  <a href="README.md">English</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="https://raw.githubusercontent.com/zhw123456789/takeover/97b54e5dc34bf99af94a856429e28e8b06f6a854/chase-still.webp">
    <img src="https://raw.githubusercontent.com/zhw123456789/takeover/97b54e5dc34bf99af94a856429e28e8b06f6a854/chase-happywan.webp" width="100%" alt="左上是车辆和机位，左下是白模预演，右侧是同一段夜间追车经 HappyWan 重绘的成片。">
  </picture>
  <br>
  <sub><b>NEEDLE’S EYE</b> &nbsp; / &nbsp; 15 秒 &nbsp; / &nbsp; 11 镜 &nbsp; / &nbsp; 1 次 HappyWan 重绘</sub>
</p>

**第 3 秒，两车擦身。第 9 秒，红车冲向两辆卡车之间的缝隙。** 左上看走位和机位，左下看白模预演。我们在 TAKE//OVER 里定好机位、分屏和切点，把整条预演交给 HappyWan 一次重绘。右侧是成片，细节和时序可能与白模略有出入。

| [![红车冲出两辆卡车间的空隙](projects/chase/out/K_Fire__S4r/keys/000013.png)](projects/chase/) | [![客栈里腾身越过木桌的打斗动作](projects/inn_fight/out/table_kick_2_action/keys/000030.png)](projects/inn_fight/) | [![从路口上方俯瞰追逐](projects/street_chase/out/M01_drone/keys/000053.png)](projects/street_chase/) |
| :---: | :---: | :---: |
| **夜间追车**<br>卡准擦身而过的瞬间 | **客栈打斗**<br>排一场近身戏 | **夜街追捕**<br>换机位重拍一镜 |

## 一分钟打开片场

在 **macOS** 上用 **Python 3.9+** 和支持 **WebGL 2** 的浏览器就能看完三个示例。界面为中文，预览在本地运行，无需安装 Blender、下载模型或填写 API 密钥。

```sh
git clone https://github.com/zhw123456789/takeover.git
cd takeover
python3 -B tools/studio.py 8777
```

如果下载了 ZIP，在解压后的项目目录里执行最后一行即可。

1. **[跳到第 75 帧](http://127.0.0.1:8777/cut?p=chase&play=cut&frame=75)**，用 ← 和 → 逐帧看会车。第 4 段和第 10 段都有同步分屏。
2. **[打开调度台](http://127.0.0.1:8777/build?p=chase)**，从上方再看一次红车的路线。故事里的 13 秒动作经过慢放，剪成了 15 秒、360 帧。
3. **[回到项目库](http://127.0.0.1:8777/)**，试试另一场戏。追车示例的走位已经固定，想自己排戏可以点「新建项目」。

<details>
<summary><b>展开查看仓库里的 14 段基础剪辑和机位图</b></summary>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/pass.webp">
    <img src="docs/readme/chase.webp" width="100%" alt="15 秒夜间追车。左侧俯视图标出车辆和机位，右侧剪辑在两次险情中切入同步分屏。">
  </picture>
  <br>
  <sub><b>基础剪辑</b> &nbsp; / &nbsp; 15 秒 &nbsp; / &nbsp; 14 段剪辑 &nbsp; / &nbsp; 2 次同步分屏</sub>
</p>

**第 3 秒，盯住红车。** 正面看，两台车眼看就要撞上。切到俯拍，才看清红车从哪条缝里钻了过去。两个机位拍的都是第 75 帧。左边的走位图按项目里的轨迹绘制，右边是同一时刻的 Blender 预演。

</details>

## 把摄影机从车门挪到车后，会怎样？

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/mounts.webp">
    <img src="docs/readme/retake.webp" width="100%" alt="《夜街追捕》同一段三秒动作，左边是车门机位，右边从车后跟拍，两个画面帧号同步。">
  </picture>
  <br>
  <sub><b>夜街追捕</b> &nbsp; / &nbsp; 故事帧 173–244 &nbsp; / &nbsp; 车门机位 → 后方跟拍</sub>
</p>

贴着车门拍，路面从眼前飞过。退到车后，整台车在路上的位置一目了然。这里仅改了一个机位，逐帧核对过，72 帧里每辆车的位置都和原来一致。

**自己试一次。** 打开[车门这一镜](http://127.0.0.1:8777/cut?p=street_chase&shot=R3_runner_door)，点「AI · 本镜头」，把下面这段粘进「把 AI 的回答贴回来」。点「预览改动」会列出要改的内容，这一步不会写入项目，也不用接模型。

```json
{"ops":[{"op":"shot","shot":"R3_runner_door","do":"angle"}]}
```

想让 Claude 或 ChatGPT 出一版，就写下想法，点「复制给 AI」把这镜的上下文交给模型。只发送愿意分享的内容。把回答贴回来，逐项检查后再决定是否应用。应用前请先按下方说明配置渲染环境。

## 继续拍

[镜头手法库](skills/moves/INDEX.md)收录了 72 种手法，其中 68 种带可运行的示例。可以先试试滑动变焦，再换一套[运镜方式](skills/camera/INDEX.md)或[剪辑风格](skills/edit/INDEX.md)。

<details>
<summary><b>渲染带灯光、转场和调色的 960 × 540 MP4</b></summary>

请使用可写副本，检查会更新报告，应用改动可能触发渲染。先安装 Blender（制作环境为 4.5）和 macOS Swift 工具链。可用 `BLENDER_BIN` 指定 Blender 可执行文件。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/director.py check projects/chase
.venv/bin/python tools/director.py sample projects/chase --name preview --res 960x540 --samples 16
```

成片写入 `projects/chase/out/styles/sample_preview.mp4`。一次运行一个渲染任务。要在浏览器里使用这些依赖，运行 `.venv/bin/python tools/studio.py 8778` 并[打开 8778 端口的片场](http://127.0.0.1:8778/)。

</details>

<details>
<summary><b>看源码、跑测试</b></summary>

[故事与机位逻辑](core/) · [片场界面](ui/) · [Blender 后端](backends/blender/)

```sh
python3 -B tests/test_studio.py
python3 -B tests/test_roadside.py
python3 -B tools/moves.py search dolly zoom
```

</details>

<details>
<summary><b>这个 Alpha 版包含什么</b></summary>

浏览器预览用来判断构图和时序。仓库收录了示例的相机轨迹、缩略图和基础追车剪辑。首屏另用一版 11 镜剪辑，展示素材单独托管。HappyWan 回片末尾定格了 3 帧，以对齐 15 秒预演。源码包不含付费回片、盲测剪辑或制作记录。模型交接通过手动复制粘贴完成，平台不会自动调用视频生成服务。

只打开可信的本地项目，请勿转发服务端口。MP4 编码依赖 AVFoundation，其他操作系统尚未验证。

</details>

---

<p align="center">
  <b>下一镜，你想怎么拍？</b><br>
  <a href="https://github.com/zhw123456789/takeover/issues/new">提一个镜头想法</a> &nbsp; · &nbsp;
  <a href="https://github.com/zhw123456789/takeover/releases">版本下载</a> &nbsp; · &nbsp;
  <a href="LICENSE">MIT 许可</a> &nbsp; · &nbsp;
  <a href="THIRD_PARTY.md">第三方说明</a>
</p>
