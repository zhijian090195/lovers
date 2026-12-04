"""Build the gallery hall in Blender, bake its lighting, export GLB + lightmaps.

Run:  /Applications/Blender.app/Contents/MacOS/Blender -b -P blender/build_hall.py -- [--samples 256] [--res 2048] [--only 0]
Writes assets/hall/hall.glb and assets/hall/lm_XX.png (convert to webp afterwards).
Coordinates are written in three.js space (x right, y up, z towards viewer) and converted on the way in.
"""
import bpy, bmesh, json, math, os, sys
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return type(default)(argv[argv.index(name) + 1]) if name in argv else default
SAMPLES, RES, ONLY = arg("--samples", 256), arg("--res", 2048), arg("--only", -1)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "hall"); os.makedirs(OUT, exist_ok=True)
PHOTOS = json.load(open(os.path.join(ROOT, "blender", "photos.json")))
TORII_CH = 3
CH_FROM = [0, 1, 10, 12, 16, 20]

# ---- must match index.html ----
W, HT, GAP, START, PY, Z0 = 3.4, 4.2, 6.6, -8.0, 1.68, 8.0
N = len(PHOTOS)
zOf = lambda i: START - i * GAP
LAST = zOf(N - 1); END = LAST - 13
bendX = lambda z: 1.3 * math.sin(z * 0.05) + 0.45 * math.sin(z * 0.13 + 1.3)
bendD = lambda z: 1.3 * 0.05 * math.cos(z * 0.05) + 0.45 * 0.13 * math.cos(z * 0.13 + 1.3)
portalZ = lambda k: 2.5 if k == 0 else zOf(CH_FROM[k]) + GAP * 0.5

def B(x, y, z):            # three.js -> Blender
    return Vector((x, -z, y))

# ---- scene ----
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
try:
    prefs.compute_device_type = "METAL"; prefs.get_devices()
    for d in prefs.devices: d.use = True
    sc.cycles.device = "GPU"
except Exception as e:
    print("GPU unavailable:", e)
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = False
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.055, 0.075, 0.13, 1)   # blue-hour sky: lights the street, barely reaches the hall
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.55

def mat(name, col, rough=0.8, emit=None, strength=0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*col, 1); p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = 0
    if emit:
        p.inputs["Emission Color"].default_value = (*emit, 1); p.inputs["Emission Strength"].default_value = strength
    return m
def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)
M = {
    "wall": mat("wall", srgb("#4e4036"), 0.92),
    "floor": mat("floor", srgb("#1b1715"), 0.35),
    "ceil": mat("ceil", srgb("#141110"), 0.95),
    "reveal": mat("reveal", srgb("#060505"), 0.9),
    "frame": mat("frame", srgb("#1e1814"), 0.4),
    "mat": mat("mat", srgb("#f1ebdf"), 0.9),
    "photo": mat("photo", srgb("#6a625a"), 0.6),
    "bronze": mat("bronze", srgb("#5a4632"), 0.45),
    "lacquer": mat("lacquer", srgb("#6e1a12"), 0.4),
    "black": mat("black", srgb("#141110"), 0.5),
    "fixture": mat("fixture", srgb("#16130f"), 0.5),
    "slot": mat("slot", (0, 0, 0), 1, srgb("#ffc48a"), 2.4),
    "door": mat("door", (0, 0, 0), 1, srgb("#ffe7cc"), 14.0),
    "stone": mat("stone", srgb("#8c8378"), 0.85),
    "paving": mat("paving", srgb("#57504a"), 0.7),
    "curb": mat("curb", srgb("#7a746c"), 0.8),
    "road": mat("road", srgb("#232327"), 0.3),
    "facade": mat("facade", srgb("#a8957e"), 0.85),
    "facade2": mat("facade2", srgb("#8a5c48"), 0.85),
    "facade3": mat("facade3", srgb("#6f7478"), 0.85),
    "glass": mat("glass", srgb("#10141a"), 0.2),
    "win": mat("win", (0, 0, 0), 1, srgb("#f5b56e"), 1.5),
    "shop": mat("shop", (0, 0, 0), 1, srgb("#f2b06a"), 1.3),
    "awning": mat("awning", srgb("#3c1f1c"), 0.8),
    "awning2": mat("awning2", srgb("#1f3329"), 0.8),
    "metal": mat("metal", srgb("#1a1816"), 0.5),
    "bulb": mat("bulb", (0, 0, 0), 1, srgb("#ffd49a"), 40.0),
}
MAT_ORDER = list(M.keys())

# ---- geometry helpers (everything built in three.js space) ----
class Builder:
    def __init__(self): self.v, self.f, self.m = [], [], []
    def quad(self, a, b, c, d, mname):
        i = len(self.v); self.v += [a, b, c, d]; self.f.append((i, i + 1, i + 2, i + 3)); self.m.append(MAT_ORDER.index(mname))
    def box(self, T, cx, cy, cz, sx, sy, sz, mname, skip_back=False):
        """axis-aligned box in local space, transformed by T (function local->world three coords)"""
        x0, x1, y0, y1, z0, z1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2
        P = lambda x, y, z: T(x, y, z)
        q = self.quad
        q(P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1), mname)      # front +z
        if not skip_back: q(P(x1, y0, z0), P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0), mname)
        q(P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0), P(x0, y1, z0), mname)      # top
        q(P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1), mname)      # bottom
        q(P(x1, y0, z1), P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), mname)      # right
        q(P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1), P(x0, y1, z0), mname)      # left
    def strip(self, za, zb, xs, ys, mname, step=0.5):
        """surface following the bend between za>zb; xs/ys are (a,b) across. Normal faces left-hand of a->b when walking -z"""
        n = max(1, math.ceil((za - zb) / step))
        for k in range(n):
            z1, z2 = za - (za - zb) * k / n, za - (za - zb) * (k + 1) / n
            b1, b2 = bendX(z1), bendX(z2)
            self.quad((b2 + xs[0], ys[0], z2), (b2 + xs[1], ys[1], z2), (b1 + xs[1], ys[1], z1), (b1 + xs[0], ys[0], z1), mname)
    def make(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata([B(*p) for p in self.v], [], self.f)
        for poly, mi in zip(me.polygons, self.m): poly.material_index = mi
        for k in MAT_ORDER: me.materials.append(M[k])
        me.validate()
        bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4); bm.to_mesh(me); bm.free()
        me.update()
        ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
        return ob

def anchorT(px, pz, rot, py=0.0):
    c, s = math.cos(rot), math.sin(rot)
    return lambda x, y, z: (px + x * c + z * s, py + y, pz - x * s + z * c)

# ---- chunks ----
Z_END = END
edges = [Z0] + [zOf(i) - GAP / 2 for i in range(1, N, 2)] + [Z_END - 0.01]
# merge so chunks are ~2 photos long: edges at mid-gaps after every 2nd photo
chunks = list(zip(edges[:-1], edges[1:]))
print("chunks", len(chunks))

def build_chunk(ci, za, zb):
    b = Builder()
    # floor, with a shadow-gap reveal at both walls
    b.strip(za, zb, (W - 0.04, -W + 0.04), (0, 0), "floor")
    b.strip(za, zb, (-W, -W + 0.04), (0, 0), "reveal"); b.strip(za, zb, (W - 0.04, W), (0, 0), "reveal")
    # walls: shadow gap 0-0.1, wall above; normals face into the hall
    b.strip(za, zb, (-W - 0.03, -W - 0.03), (0, 0.1), "reveal"); b.strip(za, zb, (-W, -W), (0.1, HT - 0.12), "wall")
    b.strip(za, zb, (W + 0.03, W + 0.03), (0.1, 0), "reveal");   b.strip(za, zb, (W, W), (HT - 0.12, 0.1), "wall")
    # cove: wall top steps back into a dark slot that hides a light line washing the wall
    b.strip(za, zb, (-W, -W + 0.18), (HT - 0.12, HT - 0.12), "ceil"); b.strip(za, zb, (W - 0.18, W), (HT - 0.12, HT - 0.12), "ceil")
    # ceiling with a central light slot
    b.strip(za, zb, (-W + 0.18, -0.06), (HT, HT), "ceil"); b.strip(za, zb, (0.06, W - 0.18), (HT, HT), "ceil")
    b.strip(za, zb, (-0.06, 0.06), (HT - 0.01, HT - 0.01), "slot")
    b.strip(za, zb, (-W + 0.18, -W + 0.18), (HT - 0.12, HT), "ceil"); b.strip(za, zb, (W - 0.18, W - 0.18), (HT, HT - 0.12), "ceil")
    # works in this chunk
    for i, (iw, ih) in enumerate(PHOTOS):
        z = zOf(i)
        if not (zb < z <= za): continue
        side = -1 if i % 2 == 0 else 1
        rot = -side * math.pi / 2 + math.atan(bendD(z))
        T = anchorT(bendX(z) + side * (W - 0.012), z, rot)
        a = iw / ih; h = 1.25 if a > 1 else 1.7; w = h * a
        b.box(T, 0, PY, 0.03 - 0.012, w + 0.42, h + 0.42, 0.07, "frame", True)
        b.box(T, 0, PY, 0.03, w + 0.34, h + 0.34, 0.05, "mat", True)
        b.quad(T(-w / 2, PY - h / 2, 0.0565), T(w / 2, PY - h / 2, 0.0565), T(w / 2, PY + h / 2, 0.0565), T(-w / 2, PY + h / 2, 0.0565), "photo")
        # placard backing so the wall gets its little shadow
        b.box(T, w / 2 + 0.53, PY - h / 2 + 0.05, 0.006, 0.36, 0.216, 0.012, "mat", True)
        # track light: stem + can, aimed at the work
        b.box(T, 0, HT - 0.06, 1.15, 0.02, 0.12, 0.02, "fixture")
        b.box(T, 0, HT - 0.18, 1.15, 0.13, 0.16, 0.13, "fixture")
        add_spot(T(0, HT - 0.27, 1.12), T(0, PY + 0.05, 0.03), i)
    # chapter portals
    for k in range(len(CH_FROM)):
        z = portalZ(k)
        if not (zb < z <= za): continue
        T = anchorT(bendX(z), z, math.atan(bendD(z)))
        m = "lacquer" if k == TORII_CH else "bronze"
        for s in (-1, 1): b.box(T, s * (W - 0.17), HT / 2, 0, 0.34, HT, 0.42, m)
        b.box(T, 0, HT - 0.31, 0, W * 2, 0.62, 0.42, m)
        if k == TORII_CH:
            b.box(T, 0, HT - 0.02, 0, W * 2 + 0.9, 0.12, 0.5, "black")
            b.box(T, 0, HT - 1.05, 0, W * 2 + 0.3, 0.16, 0.3, m)
    # end wall with a doorway of light
    if zb <= END + 0.02:
        T = anchorT(bendX(END), END, math.atan(bendD(END)))
        dw, dh = 1.5, 3.1
        b.quad(T(-W, 0, 0), T(-dw / 2, 0, 0), T(-dw / 2, HT, 0), T(-W, HT, 0), "wall")
        b.quad(T(dw / 2, 0, 0), T(W, 0, 0), T(W, HT, 0), T(dw / 2, HT, 0), "wall")
        b.quad(T(-dw / 2, dh, 0), T(dw / 2, dh, 0), T(dw / 2, HT, 0), T(-dw / 2, HT, 0), "wall")
        # the doorway is open now: a deep reveal through the wall, out to the street
        D = 0.6
        for (x0, x1, y0, y1, n) in [(-dw / 2, -dw / 2, 0, dh, 1), (dw / 2, dw / 2, dh, 0, 1)]:
            b.quad(T(x0, y0, 0), T(x0, y0, -D), T(x1, y1, -D), T(x1, y1, 0), "wall")
        b.quad(T(-dw / 2, dh, 0), T(-dw / 2, dh, -D), T(dw / 2, dh, -D), T(dw / 2, dh, 0), "wall")
        b.quad(T(-dw / 2, 0, 0), T(dw / 2, 0, 0), T(dw / 2, 0, -D), T(-dw / 2, 0, -D), "floor")
        # warm evening light spilling in through the open door
        al = bpy.data.lights.new("doorLight", "AREA"); al.size = 1.4; al.shape = "RECTANGLE"; al.size_y = 3.0
        al.energy = 900; al.color = srgb("#ffd9b8")
        o = bpy.data.objects.new("doorLight", al); sc.collection.objects.link(o)
        p = Vector(T(0, dh / 2, -0.75)); d = Vector(T(0, dh / 2, 1.0)) - p
        o.location = B(*p); o.rotation_euler = B(*d).to_track_quat("-Z", "Y").to_euler()
    ob = b.make(f"chunk_{ci:02d}")
    return ob

def add_spot(pos, target, i):
    l = bpy.data.lights.new(f"spot{i}", "SPOT"); l.energy = 1300; l.color = srgb("#ffdcb4")
    l.spot_size = math.radians(64); l.spot_blend = 0.85; l.shadow_soft_size = 0.06
    o = bpy.data.objects.new(f"spot{i}", l); sc.collection.objects.link(o)
    p, t = B(*pos), B(*target); o.location = p
    o.rotation_euler = (t - p).to_track_quat("-Z", "Y").to_euler()

# cove line lights: a chain of small area lights would be costly; emissive strips hidden in the cove do the job
objs = [build_chunk(ci, za, zb) for ci, (za, zb) in enumerate(chunks)]
for ci, (za, zb) in enumerate(chunks):
    cv = Builder()
    cv.strip(za, zb, (-W + 0.05, -W + 0.12), (HT - 0.125, HT - 0.125), "slot")
    cv.strip(za, zb, (W - 0.12, W - 0.05), (HT - 0.125, HT - 0.125), "slot")
    o = cv.make(f"cove_{ci:02d}")
    objs[ci].select_set(False)
    # join the coves into their chunk
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True); objs[ci].select_set(True); bpy.context.view_layer.objects.active = objs[ci]
    bpy.ops.object.join()

# ---- outside: the museum's front and an evening street ----
import random
random.seed(11)
TE = anchorT(bendX(END), END, math.atan(bendD(END)))       # local frame at the end wall; local -z walks out of the door
LIGHTS = {"lamps": [], "bulbs": [], "sconces": []}
def pt_light(name, pos, energy, color="#ffcf98", radius=0.08):
    l = bpy.data.lights.new(name, "POINT"); l.energy = energy; l.color = srgb(color); l.shadow_soft_size = radius
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.location = B(*pos)
def facade_quad(b, x0, x1, y0, y1, z, m):          # quad facing local +z (towards the museum)
    b.quad(TE(x0, y0, z), TE(x1, y0, z), TE(x1, y1, z), TE(x0, y1, z), m)
def back_quad(b, x0, x1, y0, y1, z, m):            # quad facing local -z (out to the street)
    b.quad(TE(x1, y0, z), TE(x0, y0, z), TE(x0, y1, z), TE(x1, y1, z), m)

def build_front():
    b = Builder(); dw, dh, D = 1.5, 3.1, 0.6
    # museum facade around the door
    back_quad(b, -32, -dw / 2, 0, 11, -D, "stone"); back_quad(b, dw / 2, 32, 0, 11, -D, "stone"); back_quad(b, -dw / 2, dw / 2, dh, 11, -D, "stone")
    for y in (4.6, 10.4):                                                      # string courses
        b.box(TE, 0, y, -D - 0.12, 64, 0.22, 0.24, "stone")
    b.box(TE, 0, 3.55, -D - 1.0, 4.6, 0.14, 2.0, "metal")                         # canopy over the entrance
    for sx in (-1, 1):
        b.box(TE, sx * 2.1, 1.75, -D - 1.85, 0.12, 3.5, 0.12, "metal")             # canopy posts
        b.box(TE, sx * 1.25, 2.35, -D - 0.06, 0.16, 0.34, 0.12, "bulb")            # sconces
        LIGHTS["sconces"].append(TE(sx * 1.25, 2.35, -D - 0.2)); pt_light("sconce", TE(sx * 1.25, 2.35, -D - 0.3), 45)
        for wx in (5.5, 10.5, 15.5, 20.5, 25.5):                                  # tall museum windows
            back_quad(b, sx * wx - 1.0, sx * wx + 1.0, 1.2, 4.0, -D - 0.01, "win" if wx < 12 else "glass")
            back_quad(b, sx * wx - 1.0, sx * wx + 1.0, 5.6, 9.2, -D - 0.01, "glass")
    b.box(TE, 0, -0.05, -3.6, 80, 0.1, 6.0, "paving")                             # plaza / near pavement, top at y=0
    b.box(TE, 0, -0.06, -6.7, 80, 0.12, 0.2, "curb")
    # lamps on the near pavement
    for x in range(-36, 37, 9):
        if abs(x) < 4: continue
        street_lamp(b, x, -6.2)
    return b.make("chunk_%02d" % len(objs))

def street_lamp(b, x, z):
    b.box(TE, x, 2.1, z, 0.1, 4.2, 0.1, "metal")
    b.box(TE, x, 4.3, z, 0.34, 0.42, 0.34, "bulb")
    b.box(TE, x, 4.58, z, 0.46, 0.08, 0.46, "metal")
    LIGHTS["lamps"].append(TE(x, 4.3, z)); pt_light("lamp", TE(x, 4.15, z), 320, "#ffc888", 0.12)

def build_street():
    b = Builder()
    b.box(TE, 0, -0.16, -10.8, 80, 0.08, 8.0, "road")                           # road, top at y=-0.12
    b.box(TE, 0, -0.06, -14.9, 80, 0.12, 0.2, "curb")
    b.box(TE, 0, -0.05, -16.0, 80, 0.1, 2.2, "paving")                           # far pavement
    for x in range(-31, 32, 9): street_lamp(b, x + 4.5, -15.3)
    # a row of buildings across the street, front face at z=-17.1
    x, ZF = -40.0, -17.1
    while x < 40:
        w = random.choice([6.0, 6.5, 7.0, 7.5, 8.0]); h = random.choice([9.0, 10.5, 12.0, 13.5, 15.0])
        fm = random.choice(["facade", "facade2", "facade3"]); aw = random.choice(["awning", "awning2"])
        facade_quad(b, x, x + w, 0, h, ZF, fm)
        b.box(TE, x + w / 2, h - 0.2, ZF + 0.18, w, 0.4, 0.36, fm)               # cornice
        b.box(TE, x + w / 2, 3.55, ZF + 0.08, w, 0.2, 0.16, fm)                  # shopfront fascia
        facade_quad(b, x + 0.5, x + w - 0.5, 0.15, 3.3, ZF + 0.02, "shop")      # lit shop window
        # shopfront joinery: frame, mullions, transom, a glazed door, a sign board above
        sx0, sx1 = x + 0.5, x + w - 0.5
        for xx in (sx0, sx1): b.box(TE, xx, 1.72, ZF + 0.06, 0.12, 3.2, 0.1, "metal")
        b.box(TE, (sx0 + sx1) / 2, 0.22, ZF + 0.07, sx1 - sx0, 0.24, 0.14, "metal")   # stall riser
        b.box(TE, (sx0 + sx1) / 2, 2.62, ZF + 0.06, sx1 - sx0, 0.07, 0.08, "metal")    # transom
        b.box(TE, (sx0 + sx1) / 2, 3.28, ZF + 0.06, sx1 - sx0, 0.08, 0.08, "metal")
        nm = max(2, int((sx1 - sx0) / 1.25)); dxm = (sx1 - sx0) / nm
        door = random.randrange(nm)
        for i in range(1, nm): b.box(TE, sx0 + dxm * i, 1.5, ZF + 0.06, 0.05, 2.7, 0.06, "metal")
        b.box(TE, sx0 + dxm * (door + 0.5), 1.5, ZF + 0.065, 0.04, 2.24, 0.04, "metal")      # door handle rail
        facade_quad(b, sx0 + dxm * door + 0.08, sx0 + dxm * (door + 1) - 0.08, 0.34, 2.56, ZF + 0.035, "glass")   # the door is darker glass
        b.box(TE, (sx0 + sx1) / 2, 3.9, ZF + 0.1, min(sx1 - sx0, 4.2), 0.42, 0.06, "awning" if aw == "awning2" else "awning2")   # sign board
        b.box(TE, x + w / 2, 3.35, ZF + 0.6, w - 0.6, 0.1, 1.2, aw)              # awning
        cols = max(2, int((w - 1.0) / 1.7)); step = (w - 1.2) / cols
        for row, y in enumerate(range(5, int(h) - 1, 3)):
            for c in range(cols):
                cx = x + 0.6 + step * (c + 0.5)
                lit = random.random() < 0.42
                facade_quad(b, cx - 0.42, cx + 0.42, y, y + 1.5, ZF + 0.03, "win" if lit else "glass")
                b.box(TE, cx, y - 0.06, ZF + 0.08, 1.06, 0.08, 0.16, "curb")                       # sill
                b.box(TE, cx, y + 1.56, ZF + 0.05, 1.0, 0.1, 0.08, fm)                             # lintel
                b.box(TE, cx, y + 0.75, ZF + 0.045, 0.04, 1.5, 0.04, "metal")                    # glazing bar
                b.box(TE, cx, y + 0.95, ZF + 0.045, 0.84, 0.04, 0.04, "metal")
        x += w
    # strings of lights across the street, museum front to the buildings, gently sagging
    for k, xs in enumerate(range(-27, 28, 6)):
        xa, xb = xs, xs + 3.0 * (1 if k % 2 else -1)
        a = (xa, 5.4, -0.7); c = (xb, 5.8, ZF + 0.3)
        n = 30
        for i in range(n + 1):
            t = i / n
            p = (a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t - 1.3 * 4 * t * (1 - t), a[2] + (c[2] - a[2]) * t)
            b.box(TE, p[0], p[1], p[2], 0.07, 0.07, 0.07, "bulb")
            LIGHTS["bulbs"].append(TE(*p))
            if i % 6 == 3: pt_light("bulb", TE(*p), 8, "#ffd49a", 0.05)
    return b.make("chunk_%02d" % (len(objs)))

objs.append(build_front())
objs.append(build_street())
json.dump({k: [[round(c, 3) for c in p] for p in v] for k, v in LIGHTS.items()}, open(os.path.join(OUT, "lights.json"), "w"))
print("street lights", {k: len(v) for k, v in LIGHTS.items()})

# ---- UVs + bake ----
def bake(ob, ci):
    bpy.ops.object.select_all(action="DESELECT"); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    me = ob.data
    while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="lm")
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.uv.pack_islands(margin=0.004, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new(f"lm_{ci:02d}", RES, RES, float_buffer=True)
    for m in me.materials:
        nt = m.node_tree
        for n in [n for n in nt.nodes if n.name == "LM"]: nt.nodes.remove(n)
        n = nt.nodes.new("ShaderNodeTexImage"); n.name = "LM"; n.image = img; nt.nodes.active = n
    bk = sc.render.bake
    bk.use_pass_direct = bk.use_pass_indirect = True
    bk.use_pass_diffuse = bk.use_pass_emit = True
    bk.use_pass_glossy = bk.use_pass_transmission = False
    bk.margin = 8
    bpy.ops.object.bake(type="COMBINED")
    return img

import numpy as np
def save(img, ci):
    px = np.empty(RES * RES * 4, dtype=np.float32); img.pixels.foreach_get(px); px = px.reshape(-1, 4)
    print("bake stats", ci, float(px[:, :3].max()), float(px[:, :3].mean()), flush=True)
    rgb = px[:, :3] * 1.15
    rgb = 1.0 - np.exp(-rgb * 1.6)                     # soft filmic shoulder, keeps highlights from clipping
    rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(np.clip(rgb, 0, 1), 1 / 2.4) - 0.055)
    u8 = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8).reshape(RES, RES, 3)[::-1]   # Blender rows start at the bottom
    np.save(os.path.join(OUT, f"lm_{ci:02d}.npy"), u8)

import time
for ci, ob in enumerate(objs):
    if ONLY >= 0 and ci != ONLY: continue
    t = time.time(); img = bake(ob, ci); save(img, ci); print(f"baked chunk {ci} in {time.time() - t:.1f}s", flush=True)

# ---- export: geometry + lightmap UVs only; three.js applies the baked textures ----
for l in [o for o in sc.objects if o.type == "LIGHT"]: bpy.data.objects.remove(l)
bpy.ops.object.select_all(action="DESELECT")
for ob in objs: ob.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "hall.glb"), export_format="GLB", use_selection=True,
                          export_materials="EXPORT", export_normals=False, export_texcoords=True, export_apply=True)
print("exported", flush=True)
