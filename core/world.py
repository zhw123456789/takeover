"""The baked story ("world"): scene + everything that moves, evaluated at any fractional story frame.

world.json = scene fields (objects, lights, groups, anchors, channels, events, fps, frames, world, exposure)
           + figures {id: {height, color, weapon, keys: [{f, pose, ease}]}}
           + vehicles {id: {...}} (core/vehicle.py)
Objects with `hinge` {pivot, axis (vector), channel} rotate about the pivot by the channel's angle (deg);
objects/lights with `attach` follow that object's hinge transform. Opt-in `slide` {channel, vec}: the object also moves by
vec × channel (metres) after its hinge turn (a cut lantern dropping to the ground). state_at(w) returns everything a camera, a
check or the renderer needs. Static objects stay static; moving ones are sent as `parts`.
"""
import json
import math
from pathlib import Path

from core import figure
from core.mat import I3, add, apply, flat, mul, sub
from core.story import channels_at, light_level, resolve_time


def rot_axis(axis, deg):
    x, y, z = axis
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    x, y, z = x / n, y / n, z / n
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    t = 1 - c
    return ((t * x * x + c, t * x * y - s * z, t * x * z + s * y),
            (t * x * y + s * z, t * y * y + c, t * y * z - s * x),
            (t * x * z - s * y, t * y * z + s * x, t * z * z + c))


class World:
    def __init__(self, data):
        self.d = data
        self.fps = data["fps"]
        self.interior = data.get("interior")
        # the line of action: two subjects whose connecting line the cameras must not cross (fighters, cars, talkers)
        movers = [f for f in data.get("figures", {}) if len(data["figures"][f].get("keys", [])) > 1] + list(data.get("vehicles", {}))
        self.axis = data.get("axis") or movers[:2]  # [[lo],[hi]] the camera must stay inside (indoor sets)
        self.objects = {o["id"]: o for o in data["objects"]}
        self._events = {e["id"]: e for e in data["events"]}
        self.dynamic = [oid for oid, o in self.objects.items() if "hinge" in o or "attach" in o or "slide" in o]  # ordered: deterministic output
        self.figures = data.get("figures", {})
        self.vehicles = data.get("vehicles", {})
        self._vehicle_eval = None
        if self.vehicles:
            from core.vehicle import VehicleEval
            self._vehicle_eval = VehicleEval(self)

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text()))

    # story.py helpers expect a scene dict with _events
    @property
    def scene(self):
        return {**self.d, "_events": self._events, "_objects": self.objects}

    def t(self, ref):
        return resolve_time(self.scene, ref)

    def event(self, eid):
        return self._events[eid]

    def hinge_rot(self, oid, ch):
        o = self.objects[oid]
        if "attach" in o:
            return self.hinge_rot(o["attach"], ch)
        h = o.get("hinge")
        if not h:
            return I3, None
        return rot_axis(h.get("axis", [0, 1, 0]), ch.get(h["channel"], 0.0)), h["pivot"]

    def object_pose(self, oid, ch):
        o = self.objects[oid]
        (sx, sy, sz), (x, y, z) = o["size"], o["pos"]
        centre = (x, y + sy / 2, z)
        R, piv = self.hinge_rot(oid, ch)
        if piv is not None:
            centre = add(piv, apply(R, sub(centre, piv)))
        sl = o.get("slide")
        if sl:
            k = ch.get(sl["channel"], 0.0)
            centre = add(centre, tuple(v * k for v in sl["vec"]))
        return R, centre

    def state_at(self, w):
        sc = self.scene
        ch = channels_at(sc, w)
        st = {"w": w, "channels": ch, "parts": {}, "points": {}, "dyn_lights": {}, "boxes": {}}
        st["lights"] = {L["id"]: light_level(sc, L, ch, w) for L in self.d["lights"]}
        st["light_pos"] = {}
        for L in self.d["lights"]:
            if "attach" in L:
                R, piv = self.hinge_rot(L["attach"], ch)
                if piv is not None:
                    st["light_pos"][L["id"]] = add(piv, apply(R, sub(L["pos"], piv)))
        for oid in self.dynamic:
            R, c = self.object_pose(oid, ch)
            st["parts"][oid] = flat(R, c)
        for fid, F in self.figures.items():
            p = figure.pose_at(F["keys"], w)
            world, pts = figure.pose_world(p, F.get("weapon", True), F.get("height", 1.75))
            for pn, m in figure.flat_parts(world).items():
                st["parts"][f"{fid}.{pn}"] = m
            pts["yaw"] = p.get("yaw", 0.0)
            st["points"][fid] = pts
        if self._vehicle_eval:
            self._vehicle_eval.fill(st, w)
        return st

    # ---- static geometry for checks --------------------------------------------------------------------------
    def static_boxes(self, skip=("Floor",)):
        out = []
        for oid, o in self.objects.items():
            if oid in skip or oid in self.dynamic or o.get("no_collide"):
                continue
            (sx, sy, sz), (x, y, z) = o["size"], o["pos"]
            out.append((oid, (x - sx / 2, y, z - sz / 2), (x + sx / 2, y + sy, z + sz / 2)))
        return out

    def render_world(self):
        """world.json for the Blender backend: static objects + moving part definitions."""
        parts = {}
        for oid in self.dynamic:
            o = self.objects[oid]
            parts[oid] = {"kind": o["kind"], "size": o["size"], "color": o["color"], "glow": o.get("glow")}
        for fid, F in self.figures.items():
            for pn, size in figure.part_sizes(F.get("height", 1.75), F.get("weapon", True)).items():
                col = "#c9ced6" if pn in ("blade", "guard") else "#141414" if pn == "face" else F["color"]
                if pn == "head" and F.get("head_color"):
                    col = F["head_color"]
                parts[f"{fid}.{pn}"] = {"kind": "box", "size": size, "color": col}
        if self._vehicle_eval:
            parts.update(self._vehicle_eval.part_defs())
        lights = []
        for L in self.d["lights"]:
            lights.append({k: v for k, v in L.items()})
        return {"world": self.d["world"], "exposure": self.d.get("exposure", 0.0),
                "objects": [o for oid, o in self.objects.items() if oid not in self.dynamic],
                "parts": parts, "lights": [L for L in lights if "attach" not in L],
                "dyn_lights": {**{L["id"]: {"type": "point", "color": L["color"], "watts": L["watts"],
                                            "radius": L.get("radius", 0.05)} for L in lights if "attach" in L},
                               **(self._vehicle_eval.light_defs() if self._vehicle_eval else {})}}

    def frame_for_render(self, st):
        """Per-frame dict for the renderer from a state."""
        dyn = dict(st["dyn_lights"])
        for lid, pos in st["light_pos"].items():
            dyn[lid] = {"pos": list(pos), "level": st["lights"][lid]}
        return {"parts": st["parts"], "lights": {k: round(v, 4) for k, v in st["lights"].items()}, "dyn_lights": dyn,
                "channels": {k: round(v, 4) for k, v in st["channels"].items()}}
