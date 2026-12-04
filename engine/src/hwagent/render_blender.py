"""Runs INSIDE Blender: blender -b -P render_blender.py -- params.json
Renders the KiCad board GLB + case STLs (case coords: board centred, floor z=0, mm) from a list of views, with selectable
lighting, case finish and background. All choices arrive resolved in params (see render.py for the presets)."""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

P = json.load(open(sys.argv[sys.argv.index("--") + 1]))


def look_at(obj, target):
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    return (Vector(min(p[i] for p in pts) for i in range(3)), Vector(max(p[i] for p in pts) for i in range(3)))


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes["Principled BSDF"], m.node_tree


def bevel(tree, bsdf, radius=0.35):
    """Bevel shader node rounds hard edges in the highlights, which is what makes plastic read as plastic."""
    n = tree.nodes.new("ShaderNodeBevel")
    n.inputs["Radius"].default_value = radius
    tree.links.new(n.outputs["Normal"], bsdf.inputs["Normal"])


def material(kind, rgb, name):
    m, b, t = new_mat(name)
    b.inputs["Base Color"].default_value = (*rgb, 1)
    if kind == "satin":
        b.inputs["Roughness"].default_value = 0.38
    elif kind == "matte":
        b.inputs["Roughness"].default_value = 0.75
    elif kind == "glossy":
        b.inputs["Roughness"].default_value = 0.12
        b.inputs["Coat Weight"].default_value = 0.6
    elif kind == "metal":
        b.inputs["Metallic"].default_value = 1.0
        b.inputs["Roughness"].default_value = 0.28
    elif kind in ("glass", "frosted"):  # rgb is the tint; white = untinted
        tinted = tuple(rgb) != (1.0, 1.0, 1.0)
        b.inputs["Roughness"].default_value = 0.02 if kind == "glass" else 0.5
        b.inputs["Transmission Weight"].default_value = 1.0
        b.inputs["IOR"].default_value = 1.45 if kind == "glass" else 1.3
        vol = t.nodes.new("ShaderNodeVolumeAbsorption")
        vol.inputs["Color"].default_value = (*rgb, 1) if tinted else (0.97, 0.99, 1.0, 1)
        vol.inputs["Density"].default_value = (0.08 if kind == "glass" else 0.05) if tinted else 0.004
        t.links.new(vol.outputs["Volume"], t.nodes["Material Output"].inputs["Volume"])
        b.inputs["Base Color"].default_value = (1, 1, 1, 1)
    elif kind in ("smoked", "clear"):
        b.inputs["Roughness"].default_value = 0.2 if kind == "smoked" else 0.08  # frosted, not glass
        b.inputs["Transmission Weight"].default_value = 1.0
        b.inputs["IOR"].default_value = 1.15 if kind == "smoked" else 1.3
        vol = t.nodes.new("ShaderNodeVolumeAbsorption")  # thicker plastic reads darker
        vol.inputs["Color"].default_value = (0.55, 0.62, 0.72, 1) if kind == "smoked" else (0.9, 0.95, 1.0, 1)
        vol.inputs["Density"].default_value = 0.05 if kind == "smoked" else 0.01
        t.links.new(vol.outputs["Volume"], t.nodes["Material Output"].inputs["Volume"])
    bevel(t, b, 0.3 if kind in ("smoked", "clear") else 0.35)
    return m


def setup_device():
    cp = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA"):
        try:
            cp.compute_device_type = kind
            cp.get_devices()
            if any(d.type == kind for d in cp.devices):
                for d in cp.devices:
                    d.use = True
                bpy.context.scene.cycles.device = "GPU"
                return kind
        except Exception:
            continue
    return "CPU"


def softbox(loc, target, energy, size, color):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy, L.data.shape, L.data.size, L.data.size_y, L.data.color = energy, "RECTANGLE", size[0], size[1], color
    look_at(L, Vector(target))


def world(sc, bg, light):
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    t = w.node_tree
    for n in list(t.nodes):
        t.nodes.remove(n)
    out, bgn = t.nodes.new("ShaderNodeOutputWorld"), t.nodes.new("ShaderNodeBackground")
    t.links.new(bgn.outputs["Background"], out.inputs["Surface"])
    if bg == "white":
        bgn.inputs["Color"].default_value, bgn.inputs["Strength"].default_value = (0.95, 0.95, 0.95, 1), 1.0
        return
    grad, coord, ramp, mp = (t.nodes.new(k) for k in ("ShaderNodeTexGradient", "ShaderNodeTexCoord", "ShaderNodeValToRGB", "ShaderNodeMapping"))
    mp.inputs["Rotation"].default_value = (1.5708, 0, 0)
    lo, hi, k = light["world"]
    ramp.color_ramp.elements[0].color = (*lo, 1)
    ramp.color_ramp.elements[1].color = (*hi, 1)
    bgn.inputs["Strength"].default_value = k
    t.links.new(coord.outputs["Generated"], mp.inputs["Vector"])
    t.links.new(mp.outputs["Vector"], grad.inputs["Vector"])
    t.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    t.links.new(ramp.outputs["Color"], bgn.inputs["Color"])


def main():
    global light
    light = P["light"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    dev = setup_device()
    sc.cycles.samples = P["samples"]
    sc.cycles.use_denoising = True
    sc.cycles.transmission_bounces = sc.cycles.max_bounces = 12
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.resolution_x, sc.render.resolution_y = P["w"], P["h"]
    sc.render.film_transparent = P["bg"] == "transparent"
    world(sc, P["bg"], light)

    bpy.ops.wm.stl_import(filepath=P["base"])
    base = bpy.context.selected_objects[0]
    bpy.ops.wm.stl_import(filepath=P["lid"])
    lid = bpy.context.selected_objects[0]
    # CAD tessellation includes long coplanar triangles across the lid. Preserve
    # their face normals so side walls cannot bend reflections across the top.
    for shell in (base, lid):
        for face in shell.data.polygons:
            face.use_smooth = False

    bpy.ops.import_scene.gltf(filepath=P["glb"])
    for o in bpy.context.scene.objects:
        if o.parent is None and o not in (base, lid):
            o.scale *= 1000  # KiCad GLB is in metres, the case in mm
    bpy.context.view_layer.update()
    board = [o for o in bpy.context.scene.objects if o.type == "MESH" and o not in (base, lid)]
    lo, hi = bounds(board)
    c = (lo + hi) / 2
    for o in bpy.context.scene.objects:
        if o.parent is None and o not in (base, lid):
            o.location += Vector((-c.x, -c.y, P["z_board"] - lo.z))

    W, D, Z = P["overall"]
    span = max(W, D)

    bpy.ops.mesh.primitive_plane_add(size=span * 40, location=(0, 0, -0.01))
    floor = bpy.context.object
    if P["bg"] == "transparent":
        floor.is_shadow_catcher = True  # shadow only, so the PNG composites onto any page
    else:
        fm, fb, _ = new_mat("floor")
        fb.inputs["Base Color"].default_value = (0.9, 0.9, 0.92, 1) if P["bg"] == "white" else (0.09, 0.10, 0.12, 1)
        fb.inputs["Roughness"].default_value = 0.6 if P["bg"] == "white" else 0.28
        floor.data.materials.append(fm)

    for lt in light["lights"]:  # positions are in units of (span, span, Z)
        (px, py, pz), tz = lt["pos"], lt["target_z"]
        softbox((px * span, py * span, pz * Z), (0, 0, tz * Z), lt["energy"], (lt["size"][0] * span, lt["size"][1] * span), lt["color"])

    global UNDER  # lights the underside; only enabled for views that look up from below the floor
    softbox((0, 0, -span * 1.2), (0, 0, 0), 40000, (span * 1.6, span * 1.6), (1.0, 0.97, 0.92))
    UNDER = bpy.context.object
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    cam.data.clip_start, cam.data.clip_end = 1, 20000
    sc.camera = cam
    cam.data.dof.use_dof = True

    variants = P.get("variants") or [{"name": "", "finish": P["finish"]}]
    for var in variants:
        f = var["finish"]  # swap the case materials, keep the scene (the GLB import is the slow part)
        for o, kind, rgb in ((base, f["base_kind"], f["base_rgb"]), (lid, f["lid_kind"], f["lid_rgb"])):
            o.data.materials.clear()
            o.data.materials.append(material(kind, rgb, f"{var['name']}_{o.name}"))
        for v in P["views"]:
            render_view(v, var["name"], sc, cam, lid, floor, span, Z)
    print("RENDER_DEVICE", dev)


def render_view(v, variant, sc, cam, lid, floor, span, Z):
    floor.hide_render = not v.get("floor", True)  # the bottom view looks up from under the floor
    UNDER.hide_render = v.get("floor", True)
    lid.location.z = Z * v.get("lift", 0)
    lid.hide_render = v.get("lid", "on") == "off"
    az, el = math.radians(v["az"]), math.radians(v["el"])
    direction = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    ext = max(span, Z * 2.3 if v.get("lift") else 0) * 1.1
    center = Vector(v["focus"]) if v.get("focus") else Vector((0, 0, Z * (0.42 + 0.6 * v.get("lift", 0))))
    if v.get("ortho"):
        cam.data.type, cam.data.ortho_scale = "ORTHO", ext * 1.25 / v.get("zoom", 1)
        cam.data.dof.use_dof = False
        cam.location = center + direction * span * 4
    else:
        cam.data.type, cam.data.lens, cam.data.dof.use_dof = "PERSP", v.get("lens", 70), True
        cam.location = center + direction * ext * 2.9 / v.get("zoom", 1)
        cam.data.dof.focus_distance = (cam.location - center).length
        cam.data.dof.aperture_fstop = v.get("fstop", 9)
    look_at(cam, center)
    outdir = os.path.join(P["out"], variant) if variant else P["out"]
    os.makedirs(outdir, exist_ok=True)
    sc.render.filepath = os.path.join(outdir, v["name"] + ".png")
    bpy.ops.render.render(write_still=True)


main()
