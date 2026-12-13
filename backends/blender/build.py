"""Shared Blender scene builder. Contract (all scene coordinates: metres, +Y up):

world.json: objects (static boxes/cylinders/spheres, base pivot), parts (moving pieces: kind, size, color, glow),
            lights (static point/sun with channel + flicker), dyn_lights (spot/point that move), world, exposure.
track frame: parts {id: 12 floats (row-major R, centre)}, lights {id: level}, dyn_lights {id: {pos, dir, level}},
             channels {name: level} (glow), cam, look, focal, roll, optional dof {focus_m, fstop} (no dof = all sharp),
             optional rig {lamp id: {pos, dir, watts, color, spot_deg, radius, haze}} (shot lamps) and ev (exposure shift).
world.json may carry view_look (AgX contrast curve, from a light preset; core/lighting.py).
Scene -> Blender axes: (x, y, z) -> (x, -z, y).
"""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

C = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))


def B(p):
    return Vector((p[0], -p[2], p[1]))


def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:  # short form #abc
        h = "".join(c * 2 for c in h)
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]


class Built:
    def __init__(self, W, res=(960, 540), samples=16):
        self.W = W
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = self.sc = bpy.context.scene
        for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                sc.render.engine = engine
                break
            except TypeError:
                continue
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.resolution_percentage = 100
        sc.eevee.taa_render_samples = samples
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = W.get("view_look", "AgX - Medium High Contrast")  # light presets pick the contrast curve
        sc.view_settings.exposure = W.get("exposure", 0.0)
        sc.render.image_settings.file_format = "PNG"
        world = bpy.data.worlds.new("World")
        sc.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes["Background"]
        bg.inputs["Color"].default_value = (*hex_rgb(W["world"]["color"]), 1)
        bg.inputs["Strength"].default_value = W["world"]["strength"]
        self.mats, self.glows = {}, []
        for o in W["objects"]:
            sx, sy, sz = o["size"]
            x, y, z = o["pos"]
            if o.get("image"):  # opt-in (demo_oner): a picture on a plane facing `image_facing`, e.g. a painting on a wall
                self._image_plane(o)
                continue
            ob = self._mesh(o["id"], o["kind"], o["size"], o["color"], o.get("glow"))
            ob.location = B((x, y + sy / 2, z))
            if o.get("yaw"):
                ob.rotation_euler = (0, 0, math.radians(o["yaw"]))
            if o.get("R"):  # opt-in (demo_rooftop): full rotation about the box centre, scene axes, row-major 3x3 (as parts):
                # pitched roof slabs, tile courses, a lightning bolt
                Rm = o["R"]
                M = (C @ Matrix((Rm[0:3], Rm[3:6], Rm[6:9])) @ C.transposed()).to_4x4()
                M.translation = B((x, y + sy / 2, z))
                ob.matrix_world = M
        self.parts = {}
        for pid, d in W.get("parts", {}).items():
            self.parts[pid] = self._mesh(pid, d["kind"], d["size"], d["color"], d.get("glow"))
            if d.get("wire"):  # opt-in (demo_oner): draw only the edges (a camera frustum gizmo)
                mod = self.parts[pid].modifiers.new("wire", "WIREFRAME")
                mod.thickness, mod.use_replace = d["wire"], True
                self.parts[pid]["_looked"] = 1
            if d.get("shadow") is False:  # opt-in: casts no shadow (a gizmo must not darken the set)
                self.parts[pid].visible_shadow = False
                self.parts[pid]["_looked"] = 1
        self.lights = {}
        for L in W["lights"]:
            if L["type"] == "point":
                data = bpy.data.lights.new(L["id"], "POINT")
                data.energy, data.shadow_soft_size = L["watts"], L.get("radius", 0.05)
                ob = bpy.data.objects.new(L["id"], data)
                ob.location = B(L["pos"])
                base = L["watts"]
            elif L["type"] == "area":  # soft overhead key: readable figures for V2V without killing the mood
                data = bpy.data.lights.new(L["id"], "AREA")
                data.energy, data.shape = L["watts"], "RECTANGLE"
                data.size, data.size_y = L["size"][0], L["size"][1]
                ob = bpy.data.objects.new(L["id"], data)
                ob.location = B(L["pos"])
                base = L["watts"]
            else:
                data = bpy.data.lights.new(L["id"], "SUN")
                data.energy, data.angle = L["strength"], math.radians(0.5)
                ob = bpy.data.objects.new(L["id"], data)
                ob.rotation_euler = B(L["dir"]).normalized().to_track_quat("-Z", "Y").to_euler()
                base = L["strength"]
            data.color = hex_rgb(L["color"])
            data.use_shadow = L.get("shadow", True)
            if "volume" in L:  # opt-in (demo_rooftop): a big soft fill must not show up as a glowing ball in the fog
                data.volume_factor = L["volume"]
            if "specular" in L:  # opt-in (demo_rooftop): ... nor as a bright ball mirrored in wet ground
                data.specular_factor = L["specular"]
            sc.collection.objects.link(ob)
            self.lights[L["id"]] = (data, base)
        self.dyn = {}
        for lid, L in W.get("dyn_lights", {}).items():
            data = bpy.data.lights.new(lid, "SPOT" if L["type"] == "spot" else "POINT")
            data.color, data.energy = hex_rgb(L["color"]), L["watts"]
            data.shadow_soft_size = L.get("radius", 0.05)
            data.use_shadow = L.get("shadow", True)
            if L["type"] == "spot":
                data.spot_size, data.spot_blend = math.radians(L.get("spot_deg", 50)), 0.4
            ob = bpy.data.objects.new(lid, data)
            sc.collection.objects.link(ob)
            if "volume" in L:  # e.g. a searchlight: keep the fog from turning into a white wall, the beam card draws the shaft
                data.volume_factor = L["volume"]
            self.dyn[lid] = (ob, data, L["watts"])
        cam_data = bpy.data.cameras.new("Cam")
        cam_data.sensor_width, cam_data.sensor_fit = 36, "HORIZONTAL"
        cam_data.clip_end = 2000
        self.cam = bpy.data.objects.new("Cam", cam_data)
        sc.collection.objects.link(self.cam)
        sc.camera = self.cam
        self.look = W.get("look") or {}
        if self.look:
            self._apply_look(self.look)
        self.rig = {}  # shot lamps (core/lighting.py), made on first use and switched off when a frame does not list them
        self.ev_base = sc.view_settings.exposure  # batch.py moves this per job; a frame "ev" shifts from it

    def _apply_look(self, L):
        """Opt-in 'hero' look for reference clips that will be seen (story.json "look"): matte clay with bevels and
        AO, wet road, headlight cones in thin fog, motion blur, glare. Colours are untouched (the grey rule holds)."""
        sc, e = self.sc, self.sc.eevee
        sc.view_settings.exposure += L.get("exposure_shift", 0.0)
        for k, v in (("use_raytracing", True), ("use_gtao", True), ("use_fast_gi", True), ("gtao_distance", 1.5),
                     ("use_shadows", True), ("shadow_ray_count", 2), ("use_volumetric_shadows", True),
                     ("volumetric_end", L.get("fog_end", 160.0)), ("volumetric_tile_size", "8"), ("volumetric_samples", 48)):
            try:
                setattr(e, k, v)
            except (AttributeError, TypeError):
                pass
        rough, wet = L.get("roughness", 0.78), L.get("wet", 0.16)
        wet_ids = tuple(L.get("wet_ids", ()))
        for m in bpy.data.materials:
            p = m.node_tree.nodes.get("Principled BSDF")
            if p:
                p.inputs["Roughness"].default_value = rough
        bev = L.get("bevel", 0.0)
        for ob in list(sc.collection.objects) + [o for o in bpy.data.objects if o.users_collection]:
            if ob.type != "MESH" or ob.get("_looked"):
                continue
            ob["_looked"] = 1
            if wet_ids and ob.name.startswith(wet_ids):
                m = ob.data.materials[0].copy()
                m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = wet
                ob.data.materials[0] = m
            if bev and min(ob.dimensions) >= bev * 3:
                mod = ob.modifiers.new("bevel", "BEVEL")
                mod.width, mod.segments, mod.limit_method = bev, 2, "ANGLE"
        if L.get("fog"):
            nt = sc.world.node_tree
            vs = nt.nodes.new("ShaderNodeVolumeScatter")
            vs.inputs["Density"].default_value = L["fog"]
            vs.inputs["Anisotropy"].default_value = 0.6
            nt.links.new(vs.outputs[0], nt.nodes["World Output"].inputs["Volume"])
        for lid, (ob, data, base) in list(self.dyn.items()):
            if lid.endswith((".red", ".blue")):  # tone down the strobes so they read as a lightbar, not a paint job
                self.dyn[lid] = (ob, data, base * L.get("lightbar_gain", 1.0))
            if lid.endswith(".beam"):
                data.spot_size = math.radians(L.get("beam_deg", 38))
                data.spot_blend = 0.25
                self.dyn[lid] = (ob, data, base * L.get("beam_gain", 1.0))
        if L.get("motion_blur"):
            sc.render.use_motion_blur = True
            sc.render.motion_blur_shutter = L["motion_blur"]
            sc.render.motion_blur_position = "END"
            e.motion_blur_steps = L.get("motion_blur_steps", 1)
        if L.get("glare"):
            sc.use_nodes = True
            nt = sc.node_tree
            rl, comp = nt.nodes.get("Render Layers"), nt.nodes.get("Composite")
            g = nt.nodes.new("CompositorNodeGlare")
            for t in ("BLOOM", "FOG_GLOW"):
                try:
                    g.glare_type = t
                    break
                except TypeError:
                    continue
            g.quality, g.threshold = "MEDIUM", L.get("glare_threshold", 1.0)
            try:
                g.size = 7
            except (AttributeError, TypeError):
                pass
            nt.links.new(rl.outputs["Image"], g.inputs["Image"])
            nt.links.new(g.outputs["Image"], comp.inputs["Image"])
        if L.get("flare"):  # opt-in lens flare off the brightest lights: "streaks" (star) or "ghosts" (lens reflections)
            sc.use_nodes = True
            nt = sc.node_tree
            rl, comp = nt.nodes.get("Render Layers"), nt.nodes.get("Composite")
            src = comp.inputs["Image"].links[0].from_socket if comp.inputs["Image"].links else rl.outputs["Image"]
            g = nt.nodes.new("CompositorNodeGlare")
            g.glare_type = "STREAKS" if L["flare"] == "streaks" else "GHOSTS"
            g.quality = "MEDIUM"
            for k, v in (("Threshold", L.get("flare_threshold", 4.0)), ("Strength", L.get("flare_strength", 0.6)),
                         ("Streaks", 6), ("Fade", 0.85)):
                if k in g.inputs:  # Blender 4.5: the settings are input sockets
                    g.inputs[k].default_value = v
                else:
                    setattr(g, k.lower(), v)
            nt.links.new(src, g.inputs["Image"])
            nt.links.new(g.outputs["Image"], comp.inputs["Image"])
        if L.get("denoise"):  # opt-in: EEVEE has no denoiser; OIDN on the beauty image before glare (dark scenes get grainy)
            sc.use_nodes = True
            nt = sc.node_tree
            rl = nt.nodes.get("Render Layers")
            dn = nt.nodes.new("CompositorNodeDenoise")
            outs = [lk.to_socket for lk in list(nt.links) if lk.from_socket == rl.outputs["Image"]]
            nt.links.new(rl.outputs["Image"], dn.inputs["Image"])
            for sock in outs:
                nt.links.new(dn.outputs["Image"], sock)

    def key_motion(self, prev, fr):
        """Motion blur needs where things were a frame earlier: key the previous state at frame 0, this one at 1.
        Rotations are keyed as quaternions on the shorter arc: euler keys can jump to an equivalent triple
        (x, y, z) -> (x+180, 180-y, z+180) that make_compatible misses, and the blur then smears a full spin."""
        movers = [self.cam] + list(self.parts.values())
        for ob in movers:
            ob.rotation_mode = "QUATERNION"
        self.apply_frame(prev)
        for ob in movers:
            ob.keyframe_insert("location", frame=0)
            ob.keyframe_insert("rotation_quaternion", frame=0)
            ob.keyframe_insert("scale", frame=0)
        self.cam.data.keyframe_insert("lens", frame=0)
        prev_q = {ob.name: ob.rotation_quaternion.copy() for ob in movers}
        self.apply_frame(fr)
        for ob in movers:
            if ob.rotation_quaternion.dot(prev_q[ob.name]) < 0:
                ob.rotation_quaternion.negate()
            ob.keyframe_insert("location", frame=1)
            ob.keyframe_insert("rotation_quaternion", frame=1)
            ob.keyframe_insert("scale", frame=1)
        self.cam.data.keyframe_insert("lens", frame=1)
        self.sc.frame_set(1)

    def _mat(self, key, color, glow):
        if key in self.mats:
            return self.mats[key]
        m = bpy.data.materials.new(key)
        m.use_nodes = True
        if glow and glow.get("beam"):  # additive light shaft: transparent + emission, casts no shadow
            nt = m.node_tree
            nt.nodes.remove(nt.nodes["Principled BSDF"])
            tr, em, ad = nt.nodes.new("ShaderNodeBsdfTransparent"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeAddShader")
            em.inputs["Color"].default_value = (*hex_rgb(glow["color"]), 1)
            em.inputs["Strength"].default_value = glow["strength"]
            nt.links.new(tr.outputs[0], ad.inputs[0])
            nt.links.new(em.outputs[0], ad.inputs[1])
            nt.links.new(ad.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
            m.surface_render_method = "BLENDED"
            self.mats[key] = m
            return m
        p = m.node_tree.nodes["Principled BSDF"]
        p.inputs["Base Color"].default_value = (*hex_rgb(color), 1)
        p.inputs["Roughness"].default_value = 0.85
        if glow:
            p.inputs["Emission Color"].default_value = (*hex_rgb(glow["color"]), 1)
            p.inputs["Emission Strength"].default_value = glow["strength"]
            self.glows.append((p, glow))
        self.mats[key] = m
        return m

    def _mesh(self, name, kind, size, color, glow):
        sx, sy, sz = size
        if kind == "box":
            bpy.ops.mesh.primitive_cube_add(size=1)
        elif kind == "cone":  # axis +y (Blender +Z), tip at +0.5
            bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.5, radius2=0.0, depth=1)
        elif kind == "pyramid":  # opt-in (demo_oner): square pyramid, axis +y, apex at +0.5, base 1 × 1 (a view frustum)
            bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=math.sqrt(0.5), radius2=0.0, depth=1, rotation=(0, 0, math.pi / 4))
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        elif kind == "cylinder":
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.5, depth=1)
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=10, radius=0.5)
            bpy.ops.object.shade_smooth()
        ob = bpy.context.object
        ob.scale = (sx, sz, sy)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        ob.name = name
        ob.data.materials.append(self._mat(name if glow else color, color, glow))
        if glow and glow.get("beam"):
            ob.visible_shadow = False
            ob["_looked"] = 1  # no bevel / roughness pass
        return ob

    def _image_plane(self, o):
        """Opt-in object "image": a plane image_size [w, h] (default: size x/z by y) facing image_facing [x, y, z] (scene
        axes), centred at pos + h/2, showing the picture (base colour + `image_glow` × emission, so it reads in the dark)."""
        w, h = o.get("image_size") or (max(o["size"][0], o["size"][2]), o["size"][1])
        fx, _, fz = o.get("image_facing", (0, 0, 1))
        bpy.ops.mesh.primitive_plane_add(size=1)
        ob = bpy.context.object
        ob.name = o["id"]
        ob.scale = (w, h, 1)
        ob.rotation_euler = (math.pi / 2, 0, math.atan2(fx, fz))  # plane normal +Z -> scene facing; image up = scene +y
        x, y, z = o["pos"]
        ob.location = B((x, y + o["size"][1] / 2, z))
        m = bpy.data.materials.new(o["id"] + "_img")
        m.use_nodes = True
        nt = m.node_tree
        p = nt.nodes["Principled BSDF"]
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(o["image"])
        nt.links.new(tex.outputs["Color"], p.inputs["Base Color"])
        nt.links.new(tex.outputs["Color"], p.inputs["Emission Color"])
        p.inputs["Emission Strength"].default_value = o.get("image_glow", 0.0)
        p.inputs["Roughness"].default_value = 0.9
        ob.data.materials.append(m)
        ob["_looked"] = 1
        return ob

    def apply_frame(self, fr):
        for pid, m in fr.get("parts", {}).items():
            ob = self.parts.get(pid)
            if ob is None:
                continue
            R = Matrix((m[0:3], m[3:6], m[6:9]))
            Rb = C @ R @ C.transposed()
            M = Rb.to_4x4()
            M.translation = B(m[9:12])
            ob.matrix_world = M
        for lid, (data, base) in self.lights.items():
            data.energy = base * fr["lights"].get(lid, 1.0)
        for lid, (ob, data, base) in self.dyn.items():
            st = fr.get("dyn_lights", {}).get(lid)
            if not st:
                data.energy = 0
                continue
            ob.location = B(st["pos"])
            if "dir" in st:
                ob.rotation_euler = B(st["dir"]).normalized().to_track_quat("-Z", "Y").to_euler()
            data.energy = base * st.get("level", 1.0)
        ch = fr.get("channels", {})
        for p, glow in self.glows:
            p.inputs["Emission Strength"].default_value = glow["strength"] * ch.get(glow.get("channel"), 1.0)
        rig = fr.get("rig", {})
        for lid, R in rig.items():
            if lid not in self.rig:
                data = bpy.data.lights.new(lid, "SPOT")
                data.spot_blend = 0.5
                ob = bpy.data.objects.new(lid, data)
                self.sc.collection.objects.link(ob)
                self.rig[lid] = (ob, data)
            ob, data = self.rig[lid]
            ob.location = B(R["pos"])
            ob.rotation_euler = B(R["dir"]).normalized().to_track_quat("-Z", "Y").to_euler()
            data.energy, data.color = R["watts"], hex_rgb(R["color"])
            data.spot_size = math.radians(R["spot_deg"])
            data.shadow_soft_size = R["radius"]
            data.volume_factor = R.get("haze", 0.2)
        for lid, (ob, data) in self.rig.items():
            if lid not in rig:
                data.energy = 0
        if self.rig or fr.get("ev"):
            self.sc.view_settings.exposure = self.ev_base + fr.get("ev", 0.0)
        self.cam.location = B(fr["cam"])
        q = (B(fr["look"]) - B(fr["cam"])).to_track_quat("-Z", "Y")
        if fr.get("roll"):
            q = q @ Quaternion((0.0, 0.0, 1.0), math.radians(fr["roll"]))  # roll about the lens axis
        if self.cam.rotation_mode == "QUATERNION":
            self.cam.rotation_quaternion = q
        else:
            self.cam.rotation_euler = q.to_euler()
        self.cam.data.lens = fr["focal"]
        dof = fr.get("dof")  # opt-in shallow focus (camfx focus / rack_focus); absent = deep focus, exactly as before
        self.cam.data.dof.use_dof = bool(dof)
        if dof:
            self.cam.data.dof.focus_distance = dof["focus_m"]
            self.cam.data.dof.aperture_fstop = dof["fstop"]

    def render(self, path):
        self.sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
