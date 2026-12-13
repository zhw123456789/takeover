"""Batch render: Blender -b --factory-startup --python-exit-code 1 -P backends/blender/render.py -- \
   <world.json> <track.json> <out_dir> [--res 960x540] [--samples 16] [--frames 0,41,80 | --every 1]"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import Built  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
world_path, track_path, out_dir = Path(argv[0]), Path(argv[1]), Path(argv[2])
opts = {argv[i][2:]: argv[i + 1] for i in range(3, len(argv) - 1, 2)}
res = tuple(int(v) for v in opts.get("res", "960x540").split("x"))
only = {int(v) for v in opts["frames"].split(",")} if "frames" in opts else None
every = int(opts.get("every", 1))
out_dir.mkdir(parents=True, exist_ok=True)

W = json.loads(world_path.read_text())
T = json.loads(track_path.read_text())
b = Built(W, res, int(opts.get("samples", 16)))
for fr in T["frames"]:
    t = fr["t"]
    if (only is not None and t not in only) or (only is None and t % every):
        continue
    b.apply_frame(fr)
    b.render(out_dir / f"{t:06d}.png")
    print(f"frame {t}", flush=True)
