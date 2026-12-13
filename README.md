# TAKE//OVER

**Block a scene once. Shoot it from multiple cameras. Change the cut without restaging the action.**

[中文版](README.zh-CN.md) · [Download the alpha](https://github.com/zhw123456789/takeover/releases/tag/v0.1.0-alpha.1) · [Shot techniques](skills/moves/INDEX.md)

<img src="projects/chase/out/C_Close/keys/000020.png" alt="Front camera on the near miss" width="49%"> <img src="projects/chase/out/C_Reverse__S2s1/keys/000020.png" alt="Overhead camera at the same instant" width="49%">

Two cameras, story frame 75. The front view shows the near miss. The overhead view shows how little room the driver had.

TAKE//OVER is a local 3D previsualization studio for filmmakers and developers. Stage the action, choose cameras, and edit a shared timeline. Ask an AI assistant for changes to one shot or a whole sequence, inspect the proposed edits, and decide what to apply.

## Try the chase

The preview runs on macOS with Python 3.9+ and a WebGL 2 browser. The UI is in Chinese. Three.js, camera tracks and thumbnails are included. No API key or Blender installation is needed to preview the examples.

~~~sh
git clone https://github.com/zhw123456789/takeover.git
cd takeover
python3 -B tools/studio.py 8777
~~~

If you downloaded the release ZIP, run the last command in the extracted folder. Open the [project library](http://127.0.0.1:8777/) or [jump to the two-camera pass](http://127.0.0.1:8777/cut?p=chase&play=cut&frame=75).

- **调度 · Blocking** — inspect the chase from above and follow the action beats.
- **剪辑 · Edit** — scrub the 15-second timeline. Segments 4 and 10 show two synchronized views. Use the arrow keys to step through the cut.
- **AI 助手 · Assistant** — pick a shot, copy the context to your model, paste its proposed operations, then review them before applying. Share only material you intend to send. Editing may start a local render.

The three included projects are a night drive between two trucks, a fight at an inn and a street pursuit. The chase is the base edit with 14 segments at 24 fps. The separate blind-test cuts, paid video generations and production logs are excluded.

## Edit and render locally

Work in a writable copy. Edits and checks update local files. For rendering, install Blender (4.5 used in production), the macOS Swift toolchain and the Python dependencies. Set BLENDER_BIN to the Blender executable if needed.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/director.py check projects/chase
.venv/bin/python tools/director.py sample projects/chase --name preview --res 960x540 --samples 16
~~~

The output is `projects/chase/out/styles/sample_preview.mp4`. Run one render at a time. For browser editing with the installed dependencies, use `.venv/bin/python tools/studio.py 8778` and open port 8778.

## Development

~~~sh
python3 -B tests/test_studio.py
python3 -B tests/test_roadside.py
python3 -B tools/moves.py search dolly zoom
~~~

[Story and camera logic](core/) · [Camera skills](skills/camera/INDEX.md) · [Edit styles](skills/edit/INDEX.md) · [Blender backend](backends/blender/)

This alpha is for trusted local projects. Keep the server on loopback. The browser preview emphasizes composition and timing. Use the offline renderer for full lighting, transitions and grading. MP4 export uses AVFoundation. Other operating systems are unverified. Model handoff is manual and no video generation service is called.

[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY.md)
