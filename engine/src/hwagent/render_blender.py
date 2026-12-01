"""Runs INSIDE Blender: blender -b -P render_blender.py -- params.json
Product-style renders of the KiCad board GLB + case STLs (case coords: board centred, floor at z=0, mm).
Cycles + AgX, studio cove, three-point softbox lighting, satin graphite base, smoked-acrylic lid."""
import json
import sys

import bpy
from mathutils import Vector

P = json.load(open(sys.argv[sys.argv.index("--") + 1]))
LOOKS = {  # case colourways: base rgb, lid smoke rgb
    "graphite": ((0.045, 0.05, 0.06), (0.35, 0.40, 0.45)),
    "ivory": ((0.80, 0.78, 0.72), (0.9, 0.9, 0.92)),
}


def look_at(obj, target):
    obj.rotation_euler = (target - obj.location).to_track_quat("-Z", "Y").to_euler()


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    return (Vector(min(p[i] for p in pts) for i in range(3)), Vector(max(p[i] for p in pts) for i in range(3)))


def principled(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes["Principled BSDF"], m.node_tree


def with_bevel(tree, bsdf, radius=0.35):
    """Bevel shader node rounds hard edges in the highlights, which is what makes plastic read as plastic."""
    bev = tree.nodes.new("ShaderNodeBevel")
    bev.inputs["Radius"].default_value = radius
    tree.links.new(bev.outputs["Normal"], bsdf.inputs["Normal"])


def base_material(rgb):
    m, b, t = principled("base")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = 0.38
    b.inputs["Specular IOR Level"].default_value = 0.5
    with_bevel(t, b)
    return m


def smoked_material(rgb):
    """Smoked acrylic: glossy transmissive skin + volume absorption so thicker plastic reads darker."""
    m, b, t = principled("lid")
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = P.get("lid_rough", 0.2)  # frosted, not glass: softens the refraction swirl
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = P.get("lid_ior", 1.15)
    with_bevel(t, b, 0.3)
    vol = t.nodes.new("ShaderNodeVolumeAbsorption")
    vol.inputs["Color"].default_value = (0.55, 0.62, 0.72, 1)
    vol.inputs["Density"].default_value = P.get("lid_density", 0.05)
    t.links.new(vol.outputs["Volume"], t.nodes["Material Output"].inputs["Volume"])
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


def softbox(loc, target, energy, size_xy, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy, L.data.shape, L.data.size, L.data.size_y = energy, "RECTANGLE", size_xy[0], size_xy[1]
    L.data.color = color
    look_at(L, Vector(target))


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    dev = setup_device()
    sc.cycles.samples = P.get("samples", 96)
    sc.cycles.use_denoising = True
    sc.cycles.transmission_bounces = 12
    sc.cycles.max_bounces = 12
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.resolution_x, sc.render.resolution_y = P.get("w", 1600), P.get("h", 1200)

    # world: soft top-lit studio gradient (also lights the glossy lid reflections)
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    t = w.node_tree
    for n in list(t.nodes):
        t.nodes.remove(n)
    out, bg, grad, coord = (t.nodes.new(k) for k in ("ShaderNodeOutputWorld", "ShaderNodeBackground", "ShaderNodeTexGradient", "ShaderNodeTexCoord"))
    ramp, mapn = t.nodes.new("ShaderNodeValToRGB"), t.nodes.new("ShaderNodeMapping")
    mapn.inputs["Rotation"].default_value = (1.5708, 0, 0)  # gradient along world Z
    ramp.color_ramp.elements[0].color = (0.035, 0.04, 0.05, 1)
    ramp.color_ramp.elements[1].color = (0.55, 0.60, 0.68, 1)
    t.links.new(coord.outputs["Generated"], mapn.inputs["Vector"])
    t.links.new(mapn.outputs["Vector"], grad.inputs["Vector"])
    t.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    t.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.7
    t.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return dev


def main():
    dev = build_scene()
    sc = bpy.context.scene
    base_rgb, smoke_rgb = LOOKS[P.get("look", "graphite")]

    bpy.ops.wm.stl_import(filepath=P["base"])
    base = bpy.context.selected_objects[0]
    base.data.materials.append(base_material(base_rgb))
    bpy.ops.wm.stl_import(filepath=P["lid"])
    lid = bpy.context.selected_objects[0]
    lid.data.materials.append(smoked_material(smoke_rgb))
    for o in (base, lid):
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.shade_smooth()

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

    # studio floor: large, matte-glossy, fades into the gradient
    bpy.ops.mesh.primitive_plane_add(size=span * 40, location=(0, 0, -0.01))
    fm, fb, _ = principled("floor")
    fb.inputs["Base Color"].default_value = (0.09, 0.10, 0.12, 1)
    fb.inputs["Roughness"].default_value = 0.28
    bpy.context.object.data.materials.append(fm)

    # three-point softbox lighting (key large and warm, fill dim, rim cool from behind)
    softbox((span * 0.9, -span * 0.8, Z * 4.2), (0, 0, Z * 0.4), 90000, (span * 1.4, span * 1.0), (1.0, 0.96, 0.9))
    softbox((-span * 1.4, -span * 0.5, Z * 2.0), (0, 0, Z * 0.4), 14000, (span * 1.2, span * 0.9), (0.85, 0.9, 1.0))
    softbox((-span * 0.3, span * 1.5, Z * 2.6), (0, 0, Z * 0.5), 60000, (span * 1.5, span * 0.5), (0.7, 0.85, 1.0))

    bpy.ops.object.camera_add()
    cam = bpy.context.object
    cam.data.lens, cam.data.clip_start, cam.data.clip_end = 70, 1, 20000
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = 11
    sc.camera = cam

    def shot(name, lift, direction, center, extent, fstop=11):
        lid.location.z = lift
        d = Vector(direction).normalized()
        cam.location = Vector(center) + d * extent * 2.9
        look_at(cam, Vector(center))
        cam.data.dof.focus_distance = (cam.location - Vector(center)).length
        cam.data.dof.aperture_fstop = fstop
        sc.render.filepath = f"{P['out']}/{name}.png"
        bpy.ops.render.render(write_still=True)

    views = P.get("views", ["hero", "exploded", "front_usb"])
    if "hero" in views:
        shot("hero", 0, (0.62, -0.78, 0.42), (0, 0, Z * 0.42), span * 1.08, 9)
    if "exploded" in views:
        shot("exploded", Z * 1.15, (0.55, -0.8, 0.38), (0, 0, Z * 1.05), max(span, Z * 2.3) * 1.1, 14)
    if "front_usb" in views:
        shot("front_usb", 0, (0.16, -1, 0.2), (2, 0, Z * 0.36), span * 0.8, 5.6)
    print("RENDER_DEVICE", dev)


main()
