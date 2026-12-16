"""Render the explosion cross as a volumetric fire/smoke animation, top-down.

  blender -b -P tools/render_explosion.py -- <out_dir> [frames] [tile_px]

The cross spans 5x5 tiles (1 tile = 1 Blender unit): center at (0,0), arms to
2.3 tiles. Fire detail comes from 4D noise that is periodic along each arm with
a period of exactly one tile, so the tile slices [0.5,1.5] (middle) and
[1.5,2.5] (end) join seamlessly with the center and with themselves.
Writes <out_dir>/ex_{frame:02}.png and meta.json.
"""
import bpy, math, sys, os, json

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(argv[0] if argv else "renders/explosion")
FRAMES = int(argv[1]) if len(argv) > 1 else 16
TILE = int(argv[2]) if len(argv) > 2 else 96
SPAN = 5
L = 2.3                       # arm tip distance from the center (tiles)
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------------- render settings ----------------
scene.render.engine = "CYCLES"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    scene.cycles.device = "GPU"
except Exception as e:
    print("GPU setup failed, using CPU:", e)
scene.cycles.samples = 64
scene.cycles.use_denoising = True
scene.cycles.volume_step_rate = 0.5
scene.cycles.volume_max_steps = 512
scene.render.film_transparent = True
scene.render.resolution_x = scene.render.resolution_y = SPAN * TILE
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "Standard"

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[1].default_value = 0.0

cam_data = bpy.data.cameras.new("cam")
cam_data.type, cam_data.ortho_scale = "ORTHO", SPAN
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
cam.location = (0, 0, 6)          # straight down; +Y is screen-up
scene.camera = cam

sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 0.8
sun = bpy.data.objects.new("sun", sun_d)
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(25), math.radians(-20), 0)

# ---------------- volume domain ----------------
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
dom = bpy.context.object
dom.scale = (SPAN, SPAN, 1.2)
bpy.ops.object.transform_apply(scale=True)   # object coords == world coords

mat = bpy.data.materials.new("explosion")
mat.use_nodes = True
nt = mat.node_tree
N, Lk = nt.nodes, nt.links
for n in list(N):
    if n.type != "OUTPUT_MATERIAL":
        N.remove(n)
out = N["Material Output"]


def link(v, sock):
    if isinstance(v, (int, float)):
        sock.default_value = v
    else:
        Lk.new(v, sock)


def M(op, a, b=None, c=None):
    n = N.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b, c)):
        if v is not None:
            link(v, n.inputs[i])
    return n.outputs[0]


def value(name, v=0.0):
    n = N.new("ShaderNodeValue")
    n.label = name
    n.outputs[0].default_value = v
    return n


def combine(x, y, z):
    n = N.new("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        link(v, n.inputs[i])
    return n.outputs[0]


def noise4(vec, w, scale, detail=6, rough=0.55):
    n = N.new("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    link(vec, n.inputs["Vector"])
    link(w, n.inputs["W"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    return n.outputs["Fac"]


def remap(v, a, b, c, d, smooth=True):
    n = N.new("ShaderNodeMapRange")
    n.clamp = True
    if smooth:
        n.interpolation_type = "SMOOTHSTEP"
    link(v, n.inputs["Value"])
    for k, val in zip(("From Min", "From Max", "To Min", "To Max"), (a, b, c, d)):
        n.inputs[k].default_value = val
    return n.outputs["Result"]


# per-frame parameters (set from Python each frame)
pT = value("time")
pR = value("arm radius")
pRC = value("center radius")
pHEAT = value("heat")
pSMOKE = value("smoke")
pAMP = value("noise amp")
pEXP = value("smoke expand")

tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ")
Lk.new(tc.outputs["Object"], sep.inputs[0])
x, y, z = sep.outputs
ax, ay = M("ABSOLUTE", x), M("ABSOLUTE", y)
zz = M("SUBTRACT", z, 0.0)

T = pT.outputs[0]
R = pR.outputs[0]


def capsule(along, across):
    # distance to a capsule along one axis, tip at L, radius R
    d = M("MAXIMUM", M("SUBTRACT", along, M("SUBTRACT", L, R)), 0.0)
    r2 = M("ADD", M("ADD", M("MULTIPLY", d, d), M("MULTIPLY", across, across)), M("MULTIPLY", zz, zz))
    return M("SUBTRACT", M("SQRT", r2), R)


dh = capsule(ax, y)
dv = capsule(ay, x)
dc = M("SUBTRACT", M("SQRT", M("ADD", M("ADD", M("MULTIPLY", x, x), M("MULTIPLY", y, y)), M("MULTIPLY", zz, zz))),
       pRC.outputs[0])


def arm_noise(along, across, seed):
    # periodic in `along` with period 1, flowing outward over time
    ph = M("MULTIPLY", M("SUBTRACT", along, M("MULTIPLY", T, 0.9)), 2 * math.pi)
    rad = 0.55
    vec = combine(M("MULTIPLY", M("COSINE", ph), rad), M("MULTIPLY", M("SINE", ph), rad),
                  M("ADD", M("MULTIPLY", across, 1.6), seed))
    w = M("ADD", M("MULTIPLY", zz, 1.6), M("ADD", M("MULTIPLY", T, 1.3), seed))
    return noise4(vec, w, 2.2)


nh = arm_noise(ax, y, 0.0)
nv = arm_noise(ay, x, 17.0)
blend = remap(M("SUBTRACT", ax, ay), -0.12, 0.12, 0.0, 1.0)
mixn = N.new("ShaderNodeMix")
mixn.data_type = "FLOAT"
link(blend, mixn.inputs["Factor"])
link(nv, mixn.inputs[2])
link(nh, mixn.inputs[3])
n_arm = M("SUBTRACT", mixn.outputs["Result"], 0.5)
cvec = combine(M("MULTIPLY", x, 1.0), M("MULTIPLY", y, 1.0), M("MULTIPLY", zz, 1.0))
n_c = M("SUBTRACT", noise4(cvec, M("MULTIPLY", T, 1.6), 3.0), 0.5)

AMP = pAMP.outputs[0]
sdf_arm = M("ADD", M("MINIMUM", dh, dv), M("MULTIPLY", n_arm, AMP))
sdf_c = M("ADD", dc, M("MULTIPLY", n_c, AMP))
sdf = M("SMOOTH_MIN", sdf_arm, sdf_c, 0.06)

# fire: dense, hot core; smoke: wider, grows late
fire = remap(sdf, -0.03, 0.03, 1.0, 0.0)
heat = M("MULTIPLY", remap(sdf, -0.3, 0.03, 1.0, 0.0), pHEAT.outputs[0])
smoke = M("MULTIPLY", remap(M("SUBTRACT", sdf, pEXP.outputs[0]), -0.03, 0.06, 1.0, 0.0), pSMOKE.outputs[0])

ramp = N.new("ShaderNodeValToRGB")
link(heat, ramp.inputs["Fac"])
cr = ramp.color_ramp
cr.elements[0].position, cr.elements[0].color = 0.0, (0.5, 0.03, 0.0, 1)
cr.elements[1].position, cr.elements[1].color = 1.0, (1.0, 0.97, 0.88, 1)
for pos, col in ((0.25, (1.0, 0.12, 0.0, 1)), (0.5, (1.0, 0.38, 0.02, 1)), (0.72, (1.0, 0.7, 0.12, 1)), (0.9, (1.0, 0.9, 0.5, 1))):
    e = cr.elements.new(pos)
    e.color = col

vol = N.new("ShaderNodeVolumePrincipled")
density = M("ADD", M("MULTIPLY", fire, M("MULTIPLY", pHEAT.outputs[0], 5.0)), M("MULTIPLY", smoke, 7.0))
link(density, vol.inputs["Density"])
vol.inputs["Color"].default_value = (0.09, 0.085, 0.09, 1)
vol.inputs["Absorption Color"].default_value = (0.02, 0.02, 0.025, 1)
Lk.new(ramp.outputs["Color"], vol.inputs["Emission Color"])
link(M("MULTIPLY", M("POWER", heat, 1.25), 70.0), vol.inputs["Emission Strength"])
Lk.new(vol.outputs["Volume"], out.inputs["Volume"])
dom.data.materials.append(mat)


def smoothstep(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3 - 2 * t)


for f in range(FRAMES):
    t = f / (FRAMES - 1)
    grow = smoothstep(0.0, 0.12, t)
    heat = (0.45 + 0.55 * grow) * (1 - smoothstep(0.25, 0.78, t))
    smoke_amt = smoothstep(0.3, 0.62, t) * (1 - smoothstep(0.7, 1.0, t))
    pT.outputs[0].default_value = t * 1.6
    pR.outputs[0].default_value = 0.31 * (0.6 + 0.4 * grow) * (1 - 0.25 * smoothstep(0.6, 1.0, t))
    pRC.outputs[0].default_value = 0.40 * (0.5 + 0.5 * grow) * (1 - 0.2 * smoothstep(0.6, 1.0, t))
    pEXP.outputs[0].default_value = 0.08 * smoothstep(0.35, 1.0, t)
    pHEAT.outputs[0].default_value = heat
    pSMOKE.outputs[0].default_value = smoke_amt
    pAMP.outputs[0].default_value = 0.14 + 0.06 * t
    scene.render.filepath = os.path.join(OUT, f"ex_{f:02}.png")
    bpy.ops.render.render(write_still=True)
    print("frame", f)

json.dump({"frames": FRAMES, "tile": TILE, "span": SPAN}, open(os.path.join(OUT, "meta.json"), "w"))
print("DONE")
