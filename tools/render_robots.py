"""Model the Fuse Frenzy robots and bomb in Blender and render sprite frames.

Run headless:
  blender -b -P tools/render_robots.py -- <out_dir> [resolution] [icon]

With "icon", renders only the standing mint robot and the bomb (for the app icon).

Writes <out_dir>/bot{i}_{dir}_{n}.png (n=0 standing, 1..6 walk cycle),
<out_dir>/bomb.png and <out_dir>/meta.json (frame size + ground anchor).
"""
import bpy, math, sys, json, os
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0] if argv else "renders")
RES = int(argv[1]) if len(argv) > 1 else 128
WALK = 6
ICON = len(argv) > 2 and argv[2] == "icon"
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

COLORS = ["#2fd6a0", "#46b4f5", "#ff4f9a", "#ffc21e"]   # mint, sky, rose, gold
FACING = {"down": 0.0, "up": math.pi, "right": math.pi / 2, "left": -math.pi / 2}


# ---------------- helpers ----------------
def lin(h, k=1.0):
    c = [int(h[i:i + 2], 16) / 255 * k for i in (1, 3, 5)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1.0]


def material(name, color, rough=0.3, coat=0.0, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]

    def put(names, val):
        for n in names:
            if n in b.inputs:
                b.inputs[n].default_value = val
                return
    put(["Base Color"], color)
    put(["Roughness"], rough)
    put(["Metallic"], metal)
    put(["Coat Weight", "Clearcoat"], coat)
    put(["Coat Roughness", "Clearcoat Roughness"], 0.05)
    if emit:
        put(["Emission Color", "Emission"], emit)
        put(["Emission Strength"], strength)
    return m


def empty(name, parent=None, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    scene.collection.objects.link(o)
    o.location = loc
    o.parent = parent
    return o


def finish(o, mat, parent, subsurf=1):
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    if subsurf:
        m = o.modifiers.new("sub", "SUBSURF")
        m.levels = m.render_levels = subsurf
    o.parent = parent
    return o


def sphere(name, loc, scale, mat, parent, subsurf=1):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1, location=loc)
    o = bpy.context.object
    o.name, o.scale = name, scale
    return finish(o, mat, parent, subsurf)


def cylinder(name, loc, radius, depth, mat, parent, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    bev = o.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = min(radius, depth) * 0.35, 3
    return finish(o, mat, parent, 0)


def rounded_box(name, loc, scale, mat, parent, bevel=0.3):
    bpy.ops.mesh.primitive_cube_add(size=2, location=loc)
    o = bpy.context.object
    o.name, o.scale = name, scale
    bpy.ops.object.transform_apply(scale=True)
    bev = o.modifiers.new("bevel", "BEVEL")
    bev.width, bev.segments = min(scale) * bevel * 2, 4
    return finish(o, mat, parent, 0)


# ---------------- render setup ----------------
scene.render.engine = "CYCLES"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for dev_type in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev_type
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == dev_type]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == dev_type
                scene.cycles.device = "GPU"
                print("render device:", dev_type, [d.name for d in gpus])
                break
        except Exception:
            continue
except Exception as e:
    print("GPU setup failed, using CPU:", e)
scene.cycles.samples = 96
scene.cycles.use_denoising = True
scene.render.film_transparent = True
scene.render.resolution_x = scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
try:
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
except Exception:
    pass

world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
bgn = world.node_tree.nodes["Background"]
bgn.inputs[0].default_value = (0.20, 0.22, 0.32, 1)   # cool ambient for reflections
bgn.inputs[1].default_value = 0.6

# camera: orthographic, 40 degrees above the ground, looking "north" (+Y)
TARGET = Vector((0, 0, 0.36))
cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 1.3
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
elev = math.radians(40)
cam.location = TARGET + Vector((0, -math.cos(elev), math.sin(elev))) * 10
cam.rotation_euler = (TARGET - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam


def light(name, kind, loc, energy, size, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, kind)
    d.energy, d.color = energy, color
    if kind == "AREA":
        d.shape, d.size = "DISK", size   # round, soft highlights
    o = bpy.data.objects.new(name, d)
    scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (TARGET - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


light("key", "AREA", (-3.5, -4.5, 6.0), 900, 4.0, (1.0, 0.97, 0.92))
light("fill", "AREA", (4.5, -3.0, 2.0), 260, 4.0, (0.85, 0.9, 1.0))
light("rim", "AREA", (0.5, 4.5, 4.0), 700, 3.0, (0.8, 0.88, 1.0))


# ---------------- robot ----------------
body_mat = material("body", lin(COLORS[0]), rough=0.28, coat=0.7)
foot_mat = material("foot", lin(COLORS[0], 0.6), rough=0.35, coat=0.4)
glass = material("visor", (0.012, 0.014, 0.022, 1), rough=0.06, coat=1.0)
eye_mat = material("eye", (1, 1, 1, 1), emit=(0.85, 0.97, 1.0, 1), strength=9)
bulb = material("bulb", (1, 1, 1, 1), emit=(1.0, 0.95, 0.8, 1), strength=7)
dark = material("dark", (0.03, 0.035, 0.05, 1), rough=0.4)
stem_mat = material("stem", lin(COLORS[0], 0.8), rough=0.3, coat=0.5)

root = empty("root")
torso = empty("torso", root, (0, 0, 0.10))
sphere("body", (0, 0, 0.33), (0.36, 0.34, 0.33), body_mat, torso, 2)
sphere("visor", (0, -0.20, 0.42), (0.29, 0.16, 0.19), glass, torso, 2)
for sx in (-1, 1):
    sphere(f"eye{sx}", (sx * 0.095, -0.352, 0.43), (0.036, 0.022, 0.072), eye_mat, torso)
ant = empty("antenna", torso, (0, 0, 0.64))
cylinder("stem", (0, 0, 0.07), 0.02, 0.15, stem_mat, ant)
sphere("bulb", (0, 0, 0.16), (0.052, 0.052, 0.052), bulb, ant)
rounded_box("hatch", (0, 0.305, 0.21), (0.13, 0.04, 0.085), body_mat, torso, 0.35)
for i in range(3):
    rounded_box(f"vent{i}", (0, 0.345, 0.185 + i * 0.025), (0.045, 0.008, 0.006), dark, torso, 0.4)
feet = [sphere(f"foot{sx}", (sx * 0.15, 0, 0.055), (0.10, 0.13, 0.06), foot_mat, root) for sx in (-1, 1)]


def pose(phase=None):
    """phase None = standing; otherwise a point in the walk cycle (radians)."""
    if phase is None:
        torso.location.z = 0.10
        torso.scale = (1, 1, 1)
        torso.rotation_euler = (0, 0, 0)
        ant.rotation_euler = (0, 0, 0)
        for f in feet:
            f.location.y, f.location.z = 0, 0.055
        return
    s = math.sin(phase)
    for f, side in zip(feet, (1, -1)):
        f.location.y = -0.10 * s * side                      # stride forward/back
        f.location.z = 0.055 + 0.055 * max(0.0, math.cos(phase) * side)  # lift
    torso.location.z = 0.10 + 0.035 * abs(math.cos(phase))
    sq = 0.035 * math.cos(2 * phase)
    torso.scale = (1 + sq, 1 + sq, 1 - sq)
    torso.rotation_euler = (0.07, 0.06 * s, 0)              # lean forward, sway
    ant.rotation_euler = (0.22 * math.sin(2 * phase + 1.2), 0, 0)


def render(path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


files = []
for i, hexcol in enumerate(COLORS):
    body_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = lin(hexcol)
    foot_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = lin(hexcol, 0.6)
    stem_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = lin(hexcol, 0.8)
    if ICON and i > 0:
        break
    for dname, rz in FACING.items():
        if ICON and dname != "down":
            continue
        root.rotation_euler = (0, 0, rz)
        for n in range(1 if ICON else WALK + 1):
            pose(None if n == 0 else (n - 1) / WALK * 2 * math.pi)
            name = f"bot{i}_{dname}_{n}"
            render(os.path.join(OUT, name + ".png"))
            files.append(name)

# ground anchor (world origin) in frame pixels, for placing sprites on tiles
bpy.context.view_layer.update()
uv = world_to_camera_view(scene, cam, Vector((0, 0, 0)))
anchor = [round(uv.x * RES, 2), round((1 - uv.y) * RES, 2)]

# ---------------- bomb ----------------
for o in list(scene.objects):
    if o.type in {"MESH", "EMPTY"}:
        bpy.data.objects.remove(o, do_unlink=True)
shell = material("shell", (0.035, 0.038, 0.05, 1), rough=0.22, coat=1.0, metal=0.2)
cap = material("cap", (0.55, 0.57, 0.62, 1), rough=0.25, metal=1.0)
rope = material("rope", (0.32, 0.2, 0.1, 1), rough=0.8)
spark = material("spark", (1, 1, 1, 1), emit=(1.0, 0.55, 0.12, 1), strength=25)
b = empty("bomb")
sphere("shell", (0, 0, 0.30), (0.29, 0.29, 0.29), shell, b, 2)
tilt = (math.radians(-25), math.radians(20), 0)
cylinder("cap", (0.07, 0.07, 0.57), 0.085, 0.08, cap, b, tilt)
bpy.ops.curve.primitive_bezier_curve_add(location=(0, 0, 0))
fuse = bpy.context.object
fuse.data.bevel_depth, fuse.data.bevel_resolution = 0.018, 4
pts = fuse.data.splines[0].bezier_points
pts[0].co, pts[0].handle_left, pts[0].handle_right = (0.09, 0.09, 0.6), (0.07, 0.07, 0.55), (0.11, 0.11, 0.66)
pts[1].co, pts[1].handle_left, pts[1].handle_right = (0.2, 0.08, 0.74), (0.14, 0.12, 0.72), (0.25, 0.05, 0.76)
fuse.data.materials.append(rope)
fuse.parent = b
sphere("spark", (0.205, 0.08, 0.75), (0.04, 0.04, 0.04), spark, b)
pl = bpy.data.lights.new("sparklight", "POINT")
pl.energy, pl.color, pl.shadow_soft_size = 6, (1.0, 0.6, 0.2), 0.05
plo = bpy.data.objects.new("sparklight", pl)
scene.collection.objects.link(plo)
plo.location = (0.21, 0.02, 0.78)
render(os.path.join(OUT, "bomb.png"))
files.append("bomb")

json.dump({"res": RES, "anchor": anchor, "walk": WALK, "files": files},
          open(os.path.join(OUT, "meta.json"), "w"), indent=1)
print("DONE", len(files), "frames, anchor", anchor)
