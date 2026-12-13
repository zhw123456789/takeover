<p align="center">
  <img src="docs/readme/takeover.jpg" width="100%" alt="TAKE//OVER">
</p>

<h1 align="center">Stage it once. Shoot it from any angle.</h1>

<p align="center">
  <b>Open-source 3D previsualization for filmmakers.</b><br>
  Block the action, sync your cameras and cut the scene on one timeline.<br>
  Direct by hand or ask an AI for another take. You choose what stays.
</p>

<p align="center">
  <b><a href="https://github.com/zhw123456789/takeover/releases/download/v0.1.0-alpha.1/takeover-v0.1.0-alpha.1.zip">Download ZIP</a></b> &nbsp; · &nbsp;
  <a href="#quick-start">Quick start</a> &nbsp; · &nbsp;
  <a href="skills/moves/INDEX.md">Shot library</a> &nbsp; · &nbsp;
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="https://raw.githubusercontent.com/zhw123456789/takeover/97b54e5dc34bf99af94a856429e28e8b06f6a854/chase-still.webp">
    <img src="https://raw.githubusercontent.com/zhw123456789/takeover/97b54e5dc34bf99af94a856429e28e8b06f6a854/chase-happywan.webp" width="100%" alt="A red roadster races between two trucks. The overhead camera map and 3D previs play on the left, with the HappyWan video edit on the right.">
  </picture>
  <br>
  <sub><b>NEEDLE’S EYE</b> &nbsp; / &nbsp; 15 seconds &nbsp; / &nbsp; 11 shots &nbsp; / &nbsp; 1 HappyWan pass</sub>
</p>

**Watch the near miss at 00:03 and the gap between the trucks at 00:09.** On the left, we planned the cameras, split screens and cuts in TAKE//OVER. On the right, HappyWan reworked that entire 3D edit in one pass. Details and timing can shift during generation.

| [![Red car speeding between trucks](projects/chase/out/K_Fire__S4r/keys/000013.png)](projects/chase/) | [![A fighter vaults across a table](projects/inn_fight/out/table_kick_2_action/keys/000030.png)](projects/inn_fight/) | [![A pursuit seen from above the intersection](projects/street_chase/out/M01_drone/keys/000053.png)](projects/street_chase/) |
| :---: | :---: | :---: |
| **Needle’s Eye**<br>Time the near miss | **Inn Fight**<br>Stage a stunt | **Street Chase**<br>Swap the camera |

## Quick start

On **macOS** you can play all three scenes with **Python 3.9+** and a **WebGL 2** browser. The interface is in Chinese. Previewing is local and needs no API key, model download or Blender installation.

```sh
git clone https://github.com/zhw123456789/takeover.git
cd takeover
python3 -B tools/studio.py 8777
```

Downloaded the ZIP? Run just the last line inside the extracted folder.

1. **[Jump to frame 75](http://127.0.0.1:8777/cut?p=chase&play=cut&frame=75)** in 剪辑. Step with ← and →. Segments 4 and 10 show two angles at once.
2. **[Look down on the road](http://127.0.0.1:8777/build?p=chase)** in 调度. Follow the cars through the same pass.
3. **[Open the library](http://127.0.0.1:8777/)** to try another scene or start your own with 新建项目.

<details>
<summary><b>See the 14-segment base cut included in the download</b></summary>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/pass.webp">
    <img src="docs/readme/chase.webp" width="100%" alt="A 15-second chase. The overhead map tracks the cars and camera angles as the edit cuts to two synchronized views of a near miss.">
  </picture>
  <br>
  <sub><b>BASE CUT</b> &nbsp; / &nbsp; 15 seconds &nbsp; / &nbsp; 14 segments &nbsp; / &nbsp; 2 synchronized split screens</sub>
</p>

**Watch the red car at 00:03.** Head-on, it looks like a collision. From above, you can see the gap. Both cameras are looking at frame 75. The map on the left traces the shot data behind the Blender render on the right.

</details>

## What if the camera followed the car?

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/mounts.webp">
    <img src="docs/readme/retake.webp" width="100%" alt="The same three seconds of Street Chase rendered from the door and from behind the car. The frame counters stay in sync.">
  </picture>
  <br>
  <sub><b>STREET CHASE</b> &nbsp; / &nbsp; Story frames 173–244 &nbsp; / &nbsp; Door mount → rear chase</sub>
</p>

The door camera puts you inches from the road. Move behind the car and you can see where it sits in the lane. We changed one camera and checked all 72 frames. The vehicles followed exactly the same paths.

**Try the edit.** Open [the door shot](http://127.0.0.1:8777/cut?p=street_chase&shot=R3_runner_door), choose **AI · 本镜头** and paste this into **把 AI 的回答贴回来**. Click **预览改动** to read the proposed change without writing it. You can try this example without a model.

```json
{"ops":[{"op":"shot","shot":"R3_runner_door","do":"angle"}]}
```

For your own take, use **复制给 AI** to copy the shot context into Claude or ChatGPT. Paste the reply back, review it and decide what to apply. Share only what you intend to send. Set up rendering below before applying changes.

## Inside the studio

Explore the [shot library](skills/moves/INDEX.md) for 72 techniques, including 68 with working examples. Start with a dolly zoom, then try a new [camera rig](skills/camera/INDEX.md) or [edit style](skills/edit/INDEX.md).

<details>
<summary><b>Render a 960 × 540 MP4 with lighting, transitions and grading</b></summary>

Use a writable copy. Checks update reports, and applying edits may start a render. Install Blender (tested with 4.5) and the macOS Swift toolchain. Set `BLENDER_BIN` if the executable is in a custom location.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/director.py check projects/chase
.venv/bin/python tools/director.py sample projects/chase --name preview --res 960x540 --samples 16
```

Output lands in `projects/chase/out/styles/sample_preview.mp4`. Run one render at a time. For browser editing with these dependencies, run `.venv/bin/python tools/studio.py 8778` and open [the studio on port 8778](http://127.0.0.1:8778/).

</details>

<details>
<summary><b>Explore the code and run tests</b></summary>

[Story and camera logic](core/) · [Studio UI](ui/) · [Blender backend](backends/blender/)

```sh
python3 -B tests/test_studio.py
python3 -B tests/test_roadside.py
python3 -B tools/moves.py search dolly zoom
```

</details>

<details>
<summary><b>What ships in the alpha</b></summary>

The browser preview focuses on composition and timing. The examples include camera tracks, thumbnails and the base chase edit. The opening demo uses a separate 11-shot edit. Its final HappyWan frame holds for three extra frames to match the 15-second input. The demo media is hosted separately. The source ZIP excludes paid renders, comparison cuts and production logs. Model handoff is manual. The studio makes no calls to video generation services.

Use trusted local projects and keep the server on loopback. MP4 encoding uses AVFoundation. Other operating systems are unverified.

</details>

---

<p align="center">
  <b>Which angle would you shoot next?</b><br>
  <a href="https://github.com/zhw123456789/takeover/issues/new">Suggest a shot</a> &nbsp; · &nbsp;
  <a href="https://github.com/zhw123456789/takeover/releases">Releases</a> &nbsp; · &nbsp;
  <a href="LICENSE">MIT license</a> &nbsp; · &nbsp;
  <a href="THIRD_PARTY.md">Third-party notices</a>
</p>
