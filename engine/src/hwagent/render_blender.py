"""Runs INSIDE Blender: blender -b -P render_blender.py -- params.json
Imports the KiCad board GLB and the case STLs (case coords: board centred, floor at z=0), lights and renders."""
import json
import math
import sys

import bpy
from mathutils import Vector

P = json.load(open(sys.argv[sys.argv.index("--") + 1]))


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, rgba, rough=0.5, metal=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Alpha"].default_value = alpha
    return m


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p[i] for p in pts) for i in range(3)))
    hi = Vector((max(p[i] for p in pts) for i in range(3)))
    return lo, hi


def load_stl(path, material):
    bpy.ops.wm.stl_import(filepath=path)
    o = bpy.context.selected_objects[0]
    o.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return o


def look_at(cam, target):
    d = target - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def render(name, lid, lid_lift, direction, center, extent):
    """Camera looks at `center` from along `direction`, far enough that `extent` mm fits the frame."""
    lid.location.z = lid_lift
    cam = bpy.data.objects["Cam"]
    d = Vector(direction).normalized()
    cam.location = Vector(center) + d * extent * 2.7
    look_at(cam, Vector(center))
    bpy.context.scene.render.filepath = f"{P['out']}/{name}.png"
    bpy.ops.render.render(write_still=True)


clear()
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = P.get("w", 1600), P.get("h", 1200)
sc.render.film_transparent = False
sc.world = bpy.data.worlds.new("W")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.80, 0.84, 0.92, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6

base = load_stl(P["base"], mat("base", (0.12, 0.14, 0.17, 1), 0.45))
lid = load_stl(P["lid"], mat("lid", (0.93, 0.93, 0.95, 1), 0.4))

bpy.ops.import_scene.gltf(filepath=P["glb"])
board = [o for o in bpy.context.scene.objects if o.type == "MESH" and o not in (base, lid)]
for o in bpy.context.scene.objects:
    if o.parent is None and o not in (base, lid):
        o.scale *= 1000  # KiCad's GLB is in metres; the case is in mm
bpy.context.view_layer.update()
lo, hi = bounds(board)
c = (lo + hi) / 2
for o in board:  # centre on xy, underside at the case's board-underside height
    if o.parent is None:
        o.location += Vector((-c.x, -c.y, P["z_board"] - lo.z))
bpy.context.view_layer.update()
if P.get("flip_y"):
    for o in board:
        if o.parent is None:
            o.scale.y *= -1
            o.location.y *= -1

bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
bpy.context.object.data.materials.append(mat("floor", (0.62, 0.66, 0.74, 1), 0.85))

for loc, e, sz in (((60, -70, 90), 2200, 40), ((-80, 40, 60), 900, 60), ((0, 90, 40), 500, 60)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.data.energy, L.data.size = e, sz
    look_at(L, Vector((0, 0, 8)))
bpy.ops.object.camera_add()
bpy.context.object.name = "Cam"
bpy.context.object.data.lens = 55
sc.camera = bpy.context.object

W, D, Z = P["overall"]
span = max(W, D)
render("hero", lid, 0, (0.55, -0.8, 0.5), (0, 0, Z * 0.45), span * 1.1)
render("exploded", lid, Z * 1.1, (0.5, -0.85, 0.45), (0, 0, Z * 1.0), max(span, Z * 2.3) * 1.1)
render("front_usb", lid, 0, (0.12, -1, 0.18), (0, 0, Z * 0.4), span * 0.9)
