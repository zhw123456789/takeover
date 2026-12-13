"""Render many shots of one world in a single Blender session (the scene is built once).
Blender -b --factory-startup --python-exit-code 1 -P backends/blender/batch.py -- <jobs.json>
jobs.json: {"world": path, "res": [w, h], "samples": n, "jobs": [{"track": path, "out": dir, "frames": [..] | null, "ev": 0,
             "hide_camera": [name prefixes, optional], "fog_scale": optional world-fog multiplier}]}"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import Built  # noqa: E402

J = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
b = Built(json.loads(Path(J["world"]).read_text()), tuple(J["res"]), J["samples"])
for job in J["jobs"]:
    T = json.loads(Path(job["track"]).read_text())
    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    want = set(job["frames"]) if job.get("frames") is not None else None
    vs = b.sc.view_settings
    ev0 = vs.exposure
    vs.exposure = ev0 + job.get("ev", 0.0)  # per-job exposure (e.g. a brighter tabletop-model overview)
    b.ev_base = vs.exposure  # a frame "ev" (silhouette lamps) shifts from here
    hidden = []
    if job.get("hide_camera"):  # per-job: objects invisible to this camera but still casting shadows / blocking light
        import bpy
        hidden = [ob for ob in bpy.data.objects if ob.name.startswith(tuple(job["hide_camera"]))]
        for ob in hidden:
            ob.visible_camera = False
    fogs = []
    if "fog_scale" in job:  # per-job: scale the world fog for this camera only (a far overview inside lit fog turns white)
        import bpy
        fogs = [n for n in b.sc.world.node_tree.nodes if n.bl_idname == "ShaderNodeVolumeScatter"]
        fogs = [(n, n.inputs["Density"].default_value) for n in fogs]
        for n, d in fogs:
            n.inputs["Density"].default_value = d * job["fog_scale"]
    F = T["frames"]
    for i, fr in enumerate(F):
        if want is not None and fr["t"] not in want:
            continue
        if b.look.get("motion_blur"):
            b.key_motion(F[i - 1] if i else fr, fr)
        else:
            b.apply_frame(fr)
        b.render(out / f"{fr['t']:06d}.png")
    vs.exposure = ev0
    for ob in hidden:
        ob.visible_camera = True
    for n, d in fogs:
        n.inputs["Density"].default_value = d
    print(f"done {T['shot']}", flush=True)
