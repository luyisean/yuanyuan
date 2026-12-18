"""Shared, parameterised builder for the plush pet family (fox / hamster /
rabbit / cat), ported from build_pomeranian.py.

Each species script only holds a CONFIG dict and calls
``common.build_pet(CONFIG, OUT)`` (repo layout: OUT = blender/out/<species>/).

Run (headless, Blender 4.2 LTS, Cycles CPU) from this blender/ folder, e.g.:
    blender -b --factory-startup -P build_fox.py              # preview
    PET_FULL=1 blender -b --factory-startup -P build_fox.py   # final

Env:
    PET_FULL=1        800px / 96 samples, render_*.png + <species>.glb
                      + <species>-lite.glb
    (default)         512px / 16 samples, preview_*.png, no GLB
    PET_VIEWS=a,b     subset of front,side,back
    PET_RES / PET_SAMPLES / PET_EXPOSURE   overrides

Coordinates: Z up, pet faces -Y, sits on z = 0.

CONFIG schema (all coordinates for the pet's LEFT side = +X; parts with
``sym=True`` / ears / pads are mirrored automatically):
    species, seed
    colors: fur, white, ear, ear_tip, inner, nose, mouth, blush, tail_tip,
            stripe, whisker, pad, tooth, eye, pupil
    parts:  [{name, c, r, rot=(0,0,0), mat="main"|"white", sym=False,
              paw="front"|"hind"|None}]
    fluff:  [{on, n, r=(min,max), lift, squash, skip, top, others=[names]}]
            (see default_fluff)
    ears:   spec  or  {"L": spec, "R": spec}   (see build_ears)
    tail:   {"type": "chain", pts, radii, tip_frac, fluff, ...}
            {"type": "ball", c, r, fluff}
    face:   eye_x, eye_z, eye_r, eye_tilt, nose_z, nose_scale, mouth_z,
            mouth_scale, blush_x, blush_z, blush_scale
    extras: teeth{scale, dz, lift, thick}, stripes, whiskers, pads
            (dicts, omitted = off)
    collar: z_front, z_back, axis_y, rmax, width (band half-height)
    camera: dist, tz
"""
import math
import os
import random
import sys
import time

import bmesh
import bpy
from mathutils import Euler, Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

FULL = os.environ.get("PET_FULL") == "1"
RES = int(os.environ.get("PET_RES", 800 if FULL else 512))
SAMPLES = int(os.environ.get("PET_SAMPLES", 96 if FULL else 16))
VIEWS = [v.strip() for v in os.environ.get("PET_VIEWS", "front,side,back").split(",")
         if v.strip()]
TRI_BUDGET = 120_000
TRI_BUDGET_LITE = 60_000
VOXEL_MAIN = 0.0075
VOXEL_EAR = 0.005
BIG_PREFIXES = ("Fur_", "Ear_", "Tail")
T0 = time.time()
_TAG = ["pet"]


def log(*a):
    print(f"[{_TAG[0]} {time.time() - T0:6.1f}s]", *a, flush=True)


# --------------------------------------------------------------------------
# utilities (ported from build_pomeranian.py)
# --------------------------------------------------------------------------
def srgb(r, g, b, a=1.0):
    def c(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), a)


def hexcol(h):
    h = h.lstrip("#")
    return srgb(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def link(obj, coll):
    coll.objects.link(obj)
    return obj


def smooth_mesh(me):
    for p in me.polygons:
        p.use_smooth = True


def material(name, color, rough=0.6, metal=0.0, sss=0.0, spec=0.4,
             sheen=0.0, emission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Specular IOR Level"].default_value = spec
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.6, 0.4)
        b.inputs["Subsurface Scale"].default_value = 0.02
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.6
        b.inputs["Sheen Tint"].default_value = (1.0, 0.97, 0.92, 1.0)
    if emission:
        b.inputs["Emission Color"].default_value = color
        b.inputs["Emission Strength"].default_value = emission
    m.diffuse_color = color
    return m


def add_plush_detail(m, bump=0.35):
    """Flocked / plush feel (render-only; glTF keeps the flat base values)."""
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    fine = nt.nodes.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = 260.0
    fine.inputs["Detail"].default_value = 4.0
    fine.inputs["Roughness"].default_value = 0.6
    tuft = nt.nodes.new("ShaderNodeTexVoronoi")
    tuft.feature = "SMOOTH_F1"
    tuft.inputs["Scale"].default_value = 38.0
    tuft.inputs["Smoothness"].default_value = 0.8
    broad = nt.nodes.new("ShaderNodeTexNoise")
    broad.inputs["Scale"].default_value = 9.0
    broad.inputs["Detail"].default_value = 2.0
    for t in (fine, tuft, broad):
        nt.links.new(tc.outputs["Object"], t.inputs["Vector"])
    m1 = nt.nodes.new("ShaderNodeMath")
    m1.operation = "MULTIPLY"
    m1.inputs[1].default_value = 0.4
    nt.links.new(tuft.outputs["Distance"], m1.inputs[0])
    m2 = nt.nodes.new("ShaderNodeMath")
    m2.operation = "MULTIPLY_ADD"
    m2.inputs[1].default_value = 0.6
    nt.links.new(fine.outputs["Fac"], m2.inputs[0])
    nt.links.new(m1.outputs["Value"], m2.inputs[2])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump
    bp.inputs["Distance"].default_value = 0.004
    nt.links.new(m2.outputs["Value"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.3
    mr.inputs["From Max"].default_value = 0.7
    mr.inputs["To Min"].default_value = 0.82
    mr.inputs["To Max"].default_value = 0.95
    nt.links.new(broad.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
    base = tuple(b.inputs["Base Color"].default_value)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[6].default_value = base
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.93, 0.92, 0.90, 1)
    cr.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(m2.outputs["Value"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    return m


def plush(name, hexc, bump=0.28):
    return add_plush_detail(material(name, hexcol(hexc), rough=0.9, spec=0.25,
                                     sheen=0.5), bump=bump)


def soft_decal_material(name, color, alpha=0.75):
    """Blush: colour fades to transparent toward the decal rim."""
    m = material(name, color, rough=0.85)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "SUBTRACT"
    vm.inputs[1].default_value = (0.5, 0.5, 0.5)
    nt.links.new(tc.outputs["Generated"], vm.inputs[0])
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = (2.0, 0.0, 2.0)
    nt.links.new(vm.outputs["Vector"], mul.inputs[0])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(mul.outputs["Vector"], ln.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.95
    mr.inputs["To Min"].default_value = alpha
    mr.inputs["To Max"].default_value = 0.0
    nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], b.inputs["Alpha"])
    try:
        m.blend_method = "BLEND"
    except Exception:
        pass
    return m


class Ell:
    """Analytic ellipsoid (rotation = Euler XYZ degrees)."""

    def __init__(self, c, r, rot=(0, 0, 0)):
        self.c = Vector(c)
        self.r = Vector(r)
        self.rot = tuple(rot)
        self.R = Euler([math.radians(a) for a in rot], "XYZ").to_matrix()
        self.Ri = self.R.transposed()

    def f(self, p):
        q = self.Ri @ (Vector(p) - self.c)
        return (q.x / self.r.x) ** 2 + (q.y / self.r.y) ** 2 + (q.z / self.r.z) ** 2 - 1.0

    def from_unit(self, u):
        return self.R @ Vector((u.x * self.r.x, u.y * self.r.y, u.z * self.r.z)) + self.c

    def normal_at_unit(self, u):
        g = Vector((u.x / self.r.x, u.y / self.r.y, u.z / self.r.z))
        return (self.R @ g).normalized()


def ellipsoid(name, loc, radii, mat, coll, rot=(0, 0, 0), seg=32, rings=16,
              subsurf=1):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * radii[0], v.co.y * radii[1], v.co.z * radii[2]))
    bm.to_mesh(me)
    bm.free()
    smooth_mesh(me)
    me.materials.append(mat)
    obj = bpy.data.objects.new(name, me)
    obj.location = loc
    if isinstance(rot, Euler):
        obj.rotation_euler = rot
    else:
        obj.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    link(obj, coll)
    if subsurf:
        mod = obj.modifiers.new("Subsurf", "SUBSURF")
        mod.levels = mod.render_levels = subsurf
    return obj


def ell_obj(name, e, mat, coll, **kw):
    return ellipsoid(name, e.c, e.r, mat, coll, rot=e.rot, **kw)


def fib_dirs(n):
    ga = math.pi * (3 - math.sqrt(5))
    out = []
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append(Vector((r * math.cos(ga * i), r * math.sin(ga * i), z)))
    return out


def scatter_fluff(prefix, e, n, rmin, rmax, mat, coll, rng, others=(),
                  skip=None, lift=0.25, scale_fn=None, squash=0.75):
    """Cotton-ball tufts just inside the surface of ellipsoid `e`; points
    buried in `others` (or rejected by skip(u, p)) are dropped."""
    objs = []
    for i, u in enumerate(fib_dirs(n)):
        u = (u + Vector((rng.uniform(-.08, .08), rng.uniform(-.08, .08),
                         rng.uniform(-.08, .08)))).normalized()
        p = e.from_unit(u)
        nrm = e.normal_at_unit(u)
        if skip and skip(u, p):
            continue
        if any(o.f(p) < -0.05 for o in others):
            continue
        r = rng.uniform(rmin, rmax) * (scale_fn(u, p) if scale_fn else 1.0)
        c = p + nrm * (r * lift - r * 0.55)
        objs.append(ellipsoid(f"{prefix}_{i}", c, (r, r, r * squash), mat, coll,
                              rot=Vector((0, 0, 1)).rotation_difference(nrm).to_euler(),
                              seg=14, rings=8, subsurf=0))
    return objs


def _gather_bmesh(objs, remove=True):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in objs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(o.matrix_world)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    if remove:
        for o in objs:
            me = o.data
            bpy.data.objects.remove(o)
            if me.users == 0:
                bpy.data.meshes.remove(me)
    return bm


def merge_remesh(name, objs, mat, coll, voxel=VOXEL_MAIN, smooth=8, factor=0.5):
    """Fuse same-material parts into one watertight surface (voxel remesh of
    the union + light Laplacian smooth)."""
    n_parts = len(objs)
    bm = _gather_bmesh(objs)
    me = bpy.data.meshes.new(name + "_src")
    bm.to_mesh(me)
    bm.free()
    obj = link(bpy.data.objects.new(name, me), coll)
    rm = obj.modifiers.new("Remesh", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = voxel
    rm.adaptivity = 0.0
    if smooth:
        sm = obj.modifiers.new("Smooth", "SMOOTH")
        sm.factor = factor
        sm.iterations = smooth
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    new.name = name
    obj.modifiers.clear()
    obj.data = new
    bpy.data.meshes.remove(me)
    new.materials.clear()
    new.materials.append(mat)
    smooth_mesh(new)
    log(f"fused {name}: {n_parts} parts -> {len(new.polygons)} faces")
    return obj


def join_parts(name, objs, mat, coll):
    """Plain union (no remesh) of small same-material parts into one mesh."""
    bm = _gather_bmesh(objs)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(mat)
    for p in me.polygons:
        p.material_index = 0
    smooth_mesh(me)
    return link(bpy.data.objects.new(name, me), coll)


def tube(name, pts, radius, mat, coll, res=6):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_endpoint_u = True
    sp.order_u = min(4, len(pts))
    sp.resolution_u = res * 2
    cu.materials.append(mat)
    tmp = bpy.data.objects.new(name + "_crv", cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    me.name = name
    smooth_mesh(me)
    return link(bpy.data.objects.new(name, me), coll)


def align_rot(normal, spin_deg=0.0):
    """Euler rotating local -Y onto `normal`, then spinning around it."""
    q = Vector((0, -1, 0)).rotation_difference(normal)
    if spin_deg:
        q = Quaternion(normal, math.radians(spin_deg)) @ q
    return q.to_euler()


def frame_euler(y_axis, z_axis):
    """Euler whose local +Y = y_axis and local +Z ~ z_axis."""
    y = Vector(y_axis).normalized()
    z = (Vector(z_axis) - y * y.dot(z_axis)).normalized()
    x = y.cross(z)
    return Matrix((x, y, z)).transposed().to_euler()


def deg_euler(e):
    return tuple(math.degrees(a) for a in e)


class Surf:
    """Ray-cast helper on the real fused fur meshes (world space, several
    objects combined -> always hits the outermost visible fur)."""

    def __init__(self, objs):
        bm = _gather_bmesh(objs, remove=False)
        self.bvh = BVHTree.FromBMesh(bm)
        bm.free()

    def hit(self, origin, direction):
        loc, n, _, _ = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized())
        return loc

    def hit_n(self, origin, direction):
        direction = Vector(direction)
        loc, n, _, _ = self.bvh.ray_cast(Vector(origin), direction.normalized())
        if n is not None and n.dot(direction) < 0:
            n = -n
        return loc, n

    def front(self, x, z, d=0.012):
        """Point on the fur seen from the front (-Y) + finite-diff normal."""
        f = lambda a, b: self.hit((a, -3.0, b), (0, 1, 0))
        p = f(x, z)
        if p is None:
            log(f"WARNING: front ray missed at x={x:.3f} z={z:.3f}")
            return Vector((x, -0.3, z)), Vector((0, -1, 0))
        px, mx = f(x + d, z), f(x - d, z)
        pz, mz = f(x, z + d), f(x, z - d)
        if None in (px, mx, pz, mz):
            return p, Vector((0, -1, 0))
        n = (px - mx).cross(pz - mz).normalized()
        if n.y > 0:
            n = -n
        return p, n


def heart_mesh(name, size, depth, mat, coll, M, loc):
    """Flat extruded heart in local XZ, front face toward local -Y."""
    n = 32
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x = 16 * math.sin(t) ** 3
        z = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append(Vector((x / 34 * size, 0.0, (z + 2.5) / 34 * size)))
    bm = bmesh.new()
    front = [bm.verts.new(p) for p in pts]
    back = [bm.verts.new(p + Vector((0, depth, 0))) for p in pts]
    bm.faces.new(list(reversed(front)))
    bm.faces.new(back)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[i], front[j], back[j], back[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    obj = link(bpy.data.objects.new(name, me), coll)
    obj.matrix_world = Matrix.Translation(loc) @ M.to_4x4()
    return obj


def catmull(pts, t):
    """Uniform Catmull-Rom through Vector pts, t in [0, 1]."""
    n = len(pts) - 1
    x = min(max(t, 0.0), 1.0) * n
    i = min(int(x), n - 1)
    u = x - i
    p0, p1 = pts[max(i - 1, 0)], pts[i]
    p2, p3 = pts[i + 1], pts[min(i + 2, n)]
    return 0.5 * ((2 * p1) + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                  + (3 * p1 - p0 - 3 * p2 + p3) * u * u * u)


def lerp_list(vals, t):
    n = len(vals) - 1
    if n == 0:
        return vals[0]
    x = min(max(t, 0.0), 1.0) * n
    i = min(int(x), n - 1)
    u = x - i
    u = u * u * (3 - 2 * u)
    return vals[i] * (1 - u) + vals[i + 1] * u


# --------------------------------------------------------------------------
# fluff presets
# --------------------------------------------------------------------------
FACE_DIR = Vector((0, -1, -0.30)).normalized()
SKIPS = {
    "face": lambda u, p: u.dot(FACE_DIR) > 0.35,
    "face_ring_only": lambda u, p: not (0.35 < u.dot(FACE_DIR) <= 0.70),
    "jowl_front": lambda u, p: u.y < -0.55 and abs(u.x) < 0.6,
    "bottom": lambda u, p: p.z < 0.03,
    "front": lambda u, p: u.y < -0.5,
}


def default_fluff(count=1.0, size=1.0):
    """Pomeranian fluff layout at ~60% of its tuft count. `count` / `size`
    scale on top of that. References to absent parts are skipped; tufts go
    into the same mesh (main/white) as the part they sit on."""
    def c(n):
        return max(6, int(round(n * 0.6 * count)))

    def s(a, b):
        return (a * size, b * size)
    return [
        dict(on="Head", n=c(330), r=s(0.036, 0.046), lift=0.28, squash=0.8,
             skip="face_ring_only"),
        dict(on="Head", n=c(300), r=s(0.046, 0.058), lift=0.16, squash=0.72,
             skip="face", top=0.15),
        dict(on="Jowl", n=c(120), r=s(0.036, 0.046), lift=0.2, squash=0.75,
             skip="jowl_front", others=["Head"]),
        dict(on="Body", n=c(140), r=s(0.042, 0.054), lift=0.14, squash=0.72,
             others=["Head"]),
        dict(on="Chest", n=c(120), r=s(0.04, 0.05), lift=0.2, squash=0.78,
             others=["Head", "Jowl"]),
        dict(on="Butt", n=c(100), r=s(0.042, 0.054), lift=0.14, squash=0.72,
             skip="bottom"),
    ]


# --------------------------------------------------------------------------
# pet assembly
# --------------------------------------------------------------------------
def make_materials(cfg):
    C = dict(fur="#E8853D", white="#FBF4EA", ear=None, ear_tip="#5A3524",
             inner="#F0B4B2", nose="#2A1A14", mouth="#5B3A30", blush="#F3A3A8",
             tail_tip=None, stripe="#C8661E", whisker="#F4EEE6",
             pad="#F2A0AA", tooth="#FFFDF8", eye="#1A0D08", pupil="#0B0503")
    C.update(cfg.get("colors", {}))
    M = {
        "main": plush("Fur_Main_Mat", C["fur"]),
        "white": plush("Fur_White_Mat", C["white"]),
        "ear": plush("Fur_Ear_Mat", C["ear"] or C["fur"]),
        "ear_tip": plush("Fur_EarTip_Mat", C["ear_tip"]),
        "tail_tip": plush("Fur_TailTip_Mat", C["tail_tip"] or C["white"]),
        "inner": material("Ear_Inner", hexcol(C["inner"]), rough=0.75),
        "eye": material("Eye", hexcol(C["eye"]), rough=0.05, spec=0.45),
        "pupil": material("Pupil", hexcol(C["pupil"]), rough=0.05, spec=0.6),
        "hl": material("Eye_Highlight", hexcol("#FFFFFF"), rough=0.2, emission=2.5),
        "nose": material("Nose", hexcol(C["nose"]), rough=0.3, spec=0.5),
        "mouth": material("Mouth_Line", hexcol(C["mouth"]), rough=0.6),
        "blush": soft_decal_material("Blush", hexcol(C["blush"]), alpha=0.6),
        "tooth": material("Tooth", hexcol(C["tooth"]), rough=0.35, spec=0.5),
        "stripe": plush("Stripe_Mat", C["stripe"]),
        "whisker": material("Whisker", hexcol(C["whisker"]), rough=0.5),
        "pad": material("Paw_Pad", hexcol(C["pad"]), rough=0.55, spec=0.4),
    }
    return M


def expand_parts(parts):
    """-> list of (name, base_name, Ell, mat_key, paw_kind)."""
    out = []
    for p in parts:
        c, r, rot = p["c"], p["r"], p.get("rot", (0, 0, 0))
        mat = p.get("mat", "main")
        if p.get("sym"):
            for s, t in ((1, "L"), (-1, "R")):
                cc = (s * c[0], c[1], c[2])
                rr = (rot[0], s * rot[1], s * rot[2])
                out.append((f"{p['name']}_{t}", p["name"], Ell(cc, r, rr), mat,
                            p.get("paw")))
        else:
            out.append((p["name"], p["name"], Ell(c, r, rot), mat, p.get("paw")))
    return out


def build_fur(cfg, M, coll, rng):
    parts = expand_parts(cfg["parts"])
    by_name = {}
    for nm, base, e, mat, paw in parts:
        by_name.setdefault(nm, []).append((e, mat))
        if nm != base:
            by_name.setdefault(base, []).append((e, mat))
    white_es = [e for _, _, e, mat, _ in parts if mat == "white"]
    groups = {"main": [], "white": []}
    for nm, base, e, mat, paw in parts:
        groups[mat].append(ell_obj("_p_" + nm, e, M[mat], coll))

    for k, fl in enumerate(cfg.get("fluff", [])):
        targets = by_name.get(fl["on"])
        if not targets:
            continue
        for j, (e, mat) in enumerate(targets):
            others = [oe for on in fl.get("others", []) for oe, _ in by_name.get(on, [])]
            if mat == "main":
                others = others + white_es
            sk = SKIPS.get(fl.get("skip")) if fl.get("skip") else None
            top = fl.get("top", 0.0)
            sfn = (lambda u, p, top=top: 1.0 + top * max(0.0, u.z)) if top else None
            groups[mat] += scatter_fluff(
                f"_f{k}_{j}", e, fl["n"], fl["r"][0], fl["r"][1], M[mat], coll,
                rng, others=others, skip=sk, lift=fl.get("lift", 0.18),
                scale_fn=sfn, squash=fl.get("squash", 0.75))
    log(f"fur parts: main {len(groups['main'])}, white {len(groups['white'])}")
    fur = [merge_remesh("Fur_Main", groups["main"], M["main"], coll,
                        voxel=VOXEL_MAIN, smooth=10, factor=0.5)]
    if groups["white"]:
        fur.append(merge_remesh("Fur_White", groups["white"], M["white"], coll,
                                voxel=VOXEL_MAIN, smooth=10, factor=0.5))
    paws = [(nm[-1], e, kind) for nm, _, e, _, kind in parts if kind]
    head = by_name["Head"][0][0]
    return fur, paws, head


def build_tail(spec, M, coll, rng):
    if not spec:
        return
    main_m = M[spec.get("mat", "main")]
    if spec.get("type") == "ball":
        e = Ell(spec["c"], spec["r"] if not isinstance(spec["r"], (int, float))
                else (spec["r"],) * 3)
        objs = [ell_obj("_p_tailball", e, main_m, coll)]
        rr = min(e.r)
        objs += scatter_fluff("_tf", e, spec.get("fluff", 24), rr * 0.38, rr * 0.5,
                              main_m, coll, rng, lift=0.2, squash=0.75)
        merge_remesh("Tail", objs, main_m, coll, voxel=VOXEL_MAIN, smooth=8)
        return
    pts = [Vector(p) for p in spec["pts"]]
    radii = list(spec["radii"])
    steps = spec.get("steps", 26)
    tip = spec.get("tip_frac", 0.0)
    elong = spec.get("elong", 1.3)
    side = spec.get("side", 1)
    if side < 0:
        pts = [Vector((-p.x, p.y, p.z)) for p in pts]
    dt = 1.0 / steps
    main_e, tip_e = [], []
    for k in range(steps + 1):
        t = k * dt
        c = catmull(pts, t)
        d = catmull(pts, min(1.0, t + 0.01)) - catmull(pts, max(0.0, t - 0.01))
        rot = deg_euler(Vector((0, 0, 1)).rotation_difference(d.normalized()).to_euler())
        r = lerp_list(radii, t)
        if not tip or t <= 1 - tip + dt:
            main_e.append((t, Ell(c, (r, r, r * elong), rot)))
        if tip and t >= 1 - tip:
            tr = r * 1.03
            tip_e.append((t, Ell(c, (tr, tr, tr * elong), rot)))
    nfl = spec.get("fluff", 0)

    def make(prefix, lst, mat, fluff_ok):
        objs = [ell_obj(f"{prefix}{i}", e, mat, coll, seg=20, rings=10)
                for i, (_, e) in enumerate(lst)]
        if nfl:
            es = [e for _, e in lst]
            for i, (t, e) in enumerate(lst[::2]):
                if not fluff_ok(t):
                    continue
                objs += scatter_fluff(f"{prefix}f{i}", e, nfl, e.r.x * 0.36,
                                      e.r.x * 0.46, mat, coll, rng, lift=0.18,
                                      squash=0.72,
                                      others=[x for x in es if x is not e])
        return objs
    objs = make("_p_tail", main_e, main_m,
                lambda t: not tip or t < 1 - tip - dt)
    merge_remesh("Tail", objs, main_m, coll, voxel=VOXEL_MAIN, smooth=8)
    if tip_e:
        objs = make("_p_tailtip", tip_e, M["tail_tip"], lambda t: True)
        merge_remesh("Tail_Tip", objs, M["tail_tip"], coll, voxel=VOXEL_MAIN,
                     smooth=8)


def build_ears(cfg, surf, M, coll, head):
    """Ear = chain of flattened ellipsoids along
        c(f) = base + out*(-sink + (sink+len)*f) + bend*len*f^2
    radius r(f) = r0 + (r1-r0)*f^taper + bulge*sin(pi f); local width
    r*wide, thickness r*thick facing `face`.  Optional dark tip (tip_frac)
    and a pink inner strip on the front face (inner=(f0, f1), inner_w)."""
    ec = cfg["ears"]
    for s in (1, -1):
        t = "L" if s > 0 else "R"
        sp = ec[t] if "L" in ec else ec
        x, y = sp["x"], sp["y"]
        base = surf.hit((s * x, y, 3.0), (0, 0, -1))
        if base is None:
            base = head.from_unit(Vector((s * 0.5, 0, 0.86)).normalized())
            log(f"WARNING: ear {t} base ray missed, using head ellipsoid")
        d = sp["dir"]
        out = Vector((s * d[0], d[1], d[2])).normalized()
        b = sp.get("bend", (0, 0, 0))
        bend = Vector((s * b[0], b[1], b[2]))
        fc = sp.get("face", (0, -1, 0))
        face = Vector((s * fc[0], fc[1], fc[2])).normalized()
        L, sink = sp["len"], sp.get("sink", 0.05)
        r0, r1 = sp["r0"], sp["r1"]
        taper, bulge = sp.get("taper", 1.0), sp.get("bulge", 0.0)
        wide, thick = sp.get("wide", 1.0), sp.get("thick", 0.5)

        def C(f):
            return base + out * (-sink + (sink + L) * f) + bend * (L * f * f)

        def T(f):
            return (out * (sink + L) + bend * (2 * L * f)).normalized()

        def R(f):
            return r0 + (r1 - r0) * f ** taper + bulge * math.sin(math.pi * f)

        arc = sum((C((k + 1) / 40) - C(k / 40)).length for k in range(40))
        n = min(48, max(7, int(math.ceil(arc / (min(r0, r1) * 0.45))) + 1))
        tip_frac = sp.get("tip_frac", 0.0)
        i0, i1 = sp.get("inner", (0.3, 0.85))
        iw = sp.get("inner_w", 0.55)
        parts, tips, inner = [], [], []
        for k in range(n):
            f = k / (n - 1)
            c, tg, r = C(f), T(f), R(f)
            fr = face - tg * tg.dot(face)
            if fr.length < 1e-4:
                fr = Vector((0, -1, 0)) - tg * tg.y
            fr.normalize()
            rot = frame_euler(-fr, tg)
            parts.append(ellipsoid(f"_p_Ear{t}_{k}", c, (r * wide, r * thick, r),
                                   M["ear"], coll, rot=rot, seg=20, rings=10,
                                   subsurf=0))
            if tip_frac and f >= 1 - tip_frac:
                k2 = 1.045
                tips.append(ellipsoid(f"_p_EarTip{t}_{k}", c,
                                      (r * wide * k2, r * thick * k2, r * k2),
                                      M["ear_tip"], coll, rot=rot, seg=20,
                                      rings=10, subsurf=0))
            if i0 <= f <= i1:
                ir = r * iw
                inner.append(ellipsoid(
                    f"_p_EarIn{t}_{k}", c + fr * (r * thick * 0.62),
                    (r * wide * iw, max(0.004, r * thick * 0.45), ir * 1.3),
                    M["inner"], coll, rot=rot, seg=16, rings=8, subsurf=1))
        merge_remesh(f"Ear_{t}", parts, M["ear"], coll, voxel=VOXEL_EAR,
                     smooth=6, factor=0.5)
        if tips:
            merge_remesh(f"Ear_Tip_{t}", tips, M["ear_tip"], coll,
                         voxel=VOXEL_EAR, smooth=6, factor=0.5)
        if inner:
            join_parts(f"EarInner_{t}", inner, M["inner"], coll)


def build_face(cfg, surf, M, coll):
    F = cfg["face"]
    EYE_X, EYE_Z = F["eye_x"], F["eye_z"]
    ER, ED, EYE_TILT = F.get("eye_r", 0.056), 0.022, F.get("eye_tilt", 0.25)
    k = ER / 0.056
    for s in (-1, 1):
        t = "L" if s > 0 else "R"
        p, n = surf.front(s * EYE_X, EYE_Z)
        look = (n + Vector((0, -1.6, 0))).normalized()
        look = (look + Vector((0, 0, EYE_TILT))).normalized()
        rot = align_rot(look)
        R = rot.to_matrix()
        ax, az = R @ Vector((1, 0, 0)), R @ Vector((0, 0, 1))
        rim = []
        for kk in range(24):
            a = 2 * math.pi * kk / 24
            q = p + (ax * math.cos(a) + az * math.sin(a)) * (ER * 0.97)
            h = surf.hit(q + look * 0.3, -look)
            if h is not None:
                rim.append((h - p).dot(look))
        lift = min(max(max(rim, default=0.0) + 0.002, -0.004), 0.024)
        c = p + look * lift
        log(f"eye {t}: rim max {max(rim, default=0.0):+.4f}, lift {lift:+.4f}")

        def dome(x, z, extra=0.004):
            kq = max(0.0, 1 - (x * x + z * z) / (ER * ER))
            return Vector((x, -(ED * math.sqrt(kq)) - extra, z))

        ellipsoid(f"Eye_{t}", c, (ER, ED, ER), M["eye"], coll, rot=rot, subsurf=2)
        ellipsoid(f"Pupil_{t}", c + R @ Vector((0, -0.0115, 0)),
                  (0.046 * k, 0.0155, 0.046 * k), M["pupil"], coll, rot=rot,
                  subsurf=2)
        # same light direction both eyes: big upper-left, small lower-right
        ellipsoid(f"EyeHL_{t}", c + R @ dome(-0.018 * k, 0.020 * k),
                  (0.0165 * k, 0.004, 0.0165 * k), M["hl"], coll, rot=rot,
                  seg=20, rings=10)
        ellipsoid(f"EyeHL2_{t}", c + R @ dome(0.019 * k, -0.021 * k),
                  (0.0075 * k, 0.003, 0.0075 * k), M["hl"], coll, rot=rot,
                  seg=12, rings=6)

        bs = F.get("blush_scale", 1.0)
        bp, bn = surf.front(s * F["blush_x"], F["blush_z"])
        ellipsoid(f"Blush_{t}", bp + bn * 0.003, (0.044 * bs, 0.004, 0.028 * bs),
                  M["blush"], coll, rot=align_rot(bn, s * 10), subsurf=1)

    ns = F.get("nose_scale", 1.0)
    np_, nn = surf.front(0, F["nose_z"])
    ellipsoid("Nose", np_ + nn * 0.003, (0.022 * ns, 0.014 * ns, 0.016 * ns),
              M["nose"], coll, rot=align_rot(nn), subsurf=2)
    ellipsoid("Nose_Shine", np_ + nn * (0.003 + 0.013 * ns)
              + Vector((-0.006 * ns, 0, 0.006 * ns)),
              (0.006 * ns, 0.003, 0.0035 * ns), M["hl"], coll,
              rot=align_rot(nn), seg=12, rings=6)

    def on_face(x, z, lift=0.0025):
        p, n = surf.front(x, z, d=0.006)
        return p + n * lift
    mz, ms = F["mouth_z"], F.get("mouth_scale", 1.0)
    tube("Mouth_Philtrum", [on_face(0, mz + 0.013 * ms), on_face(0, mz + 0.007 * ms),
                            on_face(0, mz)], 0.003, M["mouth"], coll)
    for s in (-1, 1):
        tube(f"Mouth_{s}", [on_face(0, mz), on_face(s * 0.008 * ms, mz - 0.006 * ms),
                            on_face(s * 0.016 * ms, mz - 0.006 * ms),
                            on_face(s * 0.022 * ms, mz + 0.001 * ms)],
             0.003, M["mouth"], coll)
    return on_face


def build_extras(cfg, surf, M, coll, on_face, paws):
    X = cfg.get("extras", {})
    F = cfg["face"]
    if X.get("teeth"):
        T = X["teeth"]
        ts = T.get("scale", 1.0)
        tz = F["mouth_z"] - 0.0115 * ts * F.get("mouth_scale", 1.0) - T.get("dz", 0.0)
        for s in (-1, 1):
            t = "L" if s > 0 else "R"
            p, n = surf.front(s * 0.0062 * ts, tz, d=0.006)
            ellipsoid(f"Tooth_{t}", p + n * T.get("lift", 0.0015),
                      (0.0058 * ts, T.get("thick", 0.0035), 0.0085 * ts),
                      M["tooth"], coll, rot=align_rot(n), seg=16, rings=8,
                      subsurf=1)
    for i, st in enumerate(X.get("stripes", [])):
        x, z, w, l = st["x"], st["z"], st["w"], st["l"]
        tilt = st.get("tilt", 0.0)
        spin = -math.copysign(tilt, x) if x else 0.0
        p, n = surf.front(x, z)
        ellipsoid(f"Stripe_{i}", p + n * 0.001, (w, 0.007, l), M["stripe"], coll,
                  rot=align_rot(n, spin), seg=20, rings=10, subsurf=1)
    if X.get("whiskers"):
        W = X["whiskers"]
        for s in (-1, 1):
            t = "L" if s > 0 else "R"
            for i, dz in enumerate(W.get("dz", (0.012, 0.0, -0.012))):
                a = on_face(s * W["x"], W["z"] + dz * 0.5, lift=-0.002)
                ln = W.get("len", 0.17)
                m = a + Vector((s * ln * 0.5, W.get("back", 0.03) * 0.35, dz * 1.3))
                e = a + Vector((s * ln, W.get("back", 0.03), dz * 2.4 - 0.008))
                tube(f"Whisker_{t}{i + 1}", [a, m, e], W.get("radius", 0.0022),
                     M["whisker"], coll)
    if X.get("pads"):
        P = X["pads"]
        ps = P.get("scale", 1.0)
        kinds = P.get("on", "hind")
        for t, e, kind in paws:
            if kind != kinds:
                continue
            p, n = surf.front(e.c.x, e.c.z + P.get("dz", 0.0))
            rot = align_rot(n)
            R = rot.to_matrix()
            ellipsoid(f"Pad_{t}", p + n * 0.001, (0.020 * ps, 0.005, 0.014 * ps),
                      M["pad"], coll, rot=rot, subsurf=1)
            for j, (bx, bz) in enumerate(((-0.019, 0.019), (0.0, 0.026),
                                          (0.019, 0.019))):
                q = p + R @ Vector((bx * ps, 0, bz * ps))
                hp, hn = surf.front(q.x, q.z)
                ellipsoid(f"Pad_{t}_Bean{j}", hp + hn * 0.001,
                          (0.0075 * ps, 0.004, 0.0075 * ps), M["pad"], coll,
                          rot=align_rot(hn), seg=16, rings=8, subsurf=1)


def build_toes(surf, M, coll, paws):
    for t, e, kind in paws:
        if kind != "front":
            continue
        x, z, rz = e.c.x, e.c.z, e.r.z
        sc = rz / 0.042
        sx = e.r.x / 0.072
        for k in (-1, 1):
            a = surf.hit((x + k * 0.018 * sx, -3, z + 0.009 * sc), (0, 1, 0))
            b = surf.hit((x + k * 0.019 * sx, -3, z - 0.018 * sc), (0, 1, 0))
            if a is not None and b is not None:
                tube(f"Toe_{t}{k}", [a + Vector((0, -0.002, 0)),
                                     (a + b) / 2 + Vector((0, -0.003, 0)),
                                     b + Vector((0, -0.002, 0))],
                     0.0028, M["mouth"], coll)
            else:
                log(f"WARNING: toe {t}{k} ray missed")


def build_collar(cfg, surf, coll):
    """Red collar with 12 white hearts + gold tag with a small red heart
    (Tag_Char).  Band follows the outermost fused fur at the neck."""
    C = cfg.get("collar", {})
    red_m = material("Collar_Red", hexcol("#A8001A"), rough=0.5, spec=0.35)
    white_m = material("Collar_Heart", hexcol("#FFFFFF"), rough=0.4, emission=0.25)
    gold_m = material("Tag_Gold", hexcol("#D9B25C"), rough=0.28, metal=0.9)
    mark_m = material("Tag_Mark", hexcol("#B0102A"), rough=0.45, spec=0.4)

    N = 96
    z_front, z_back = C.get("z_front", 0.285), C.get("z_back", 0.365)
    axis = Vector((0, C.get("axis_y", -0.04), 0))
    rmax = C.get("rmax", 0.33)
    raw = []
    for i in range(N):
        th = 2 * math.pi * i / N
        d = Vector((math.sin(th), -math.cos(th), 0))
        z = z_front + (z_back - z_front) * (1 - math.cos(th)) / 2
        o = Vector((axis.x, axis.y, z))
        # cast from outside inward -> outermost fur (main or white)
        loc, nrm = surf.hit_n(o + d * 1.0, -d)
        r = (loc - o).length if loc is not None else rmax * 0.7
        r = min(r, rmax)
        raw.append((o, d, r, -nrm if nrm is not None else d))
    sec = []
    for i in range(N):
        rr = sum(raw[(i + k) % N][2] for k in range(-3, 4)) / 7
        nn = Vector((0, 0, 0))
        for k in range(-3, 4):
            nn += raw[(i + k) % N][3]
        o, d = raw[i][0], raw[i][1]
        n = (nn.normalized() * 0.4 + d * 0.6).normalized()
        c = o + d * (rr + 0.006)
        a = (Vector((0, 0, 1)) - n * n.z).normalized()
        sec.append((c, n, a))
    W, TI, TO = C.get("width", 0.029), 0.010, 0.010
    bm = bmesh.new()
    rings = []
    for c, n, a in sec:
        ci, co = c - n * TI, c + n * TO
        rings.append([bm.verts.new(ci - a * W), bm.verts.new(ci + a * W),
                      bm.verts.new(co + a * W), bm.verts.new(co - a * W)])
    for i in range(N):
        A, B = rings[i], rings[(i + 1) % N]
        for k in range(4):
            k2 = (k + 1) % 4
            bm.faces.new((A[k], A[k2], B[k2], B[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Collar")
    bm.to_mesh(me)
    bm.free()
    smooth_mesh(me)
    me.materials.append(red_m)
    col = link(bpy.data.objects.new("Collar", me), coll)
    sd = col.modifiers.new("Subsurf", "SUBSURF")
    sd.levels = sd.render_levels = 1

    for k in range(12):
        deg = 20 + k * 320 / 11
        i = int(round(deg / 360 * N)) % N
        c, n, a = sec[i]
        t = (-n).cross(a).normalized()
        a2 = t.cross(-n).normalized()
        Mx = Matrix((t, -n, a2)).transposed()
        heart_mesh(f"Collar_Heart_{k}", 0.047, 0.006, white_m, coll, Mx,
                   c + n * (TO + 0.002) - a2 * 0.020)

    c0, n0, a0 = sec[0]
    bottom = c0 + n0 * 0.004 - a0 * W * 0.8
    ellipsoid("Tag_Bail", bottom + Vector((0, -0.006, -0.008)),
              (0.008, 0.005, 0.012), gold_m, coll, seg=16, rings=8)
    R_TAG, DEPTH = 0.044, 0.007
    rot = Euler((math.radians(76), 0, 0), "XYZ")
    Rm = rot.to_matrix()
    fn = Rm @ Vector((0, 0, 1))
    centre = bottom + Vector((0, -0.010, -0.016 - R_TAG))
    hit = surf.hit((0, -3, centre.z), (0, 1, 0))
    if hit is not None:
        centre.y = min(centre.y, hit.y - DEPTH * 0.6)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48,
                          radius1=R_TAG, radius2=R_TAG, depth=DEPTH)
    me = bpy.data.meshes.new("Tag")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(gold_m)
    tag = link(bpy.data.objects.new("Tag", me), coll)
    tag.location = centre
    tag.rotation_euler = rot
    bv = tag.modifiers.new("Bevel", "BEVEL")
    bv.width = 0.0018
    bv.segments = 2
    for p in me.polygons:
        p.use_smooth = len(p.vertices) == 4
    # Tag_Char: small raised red heart on the disc face (not 圓 = pom only)
    up = Rm @ Vector((0, 1, 0))
    Mh = Matrix((Vector((1, 0, 0)), -fn, up)).transposed()
    heart_mesh("Tag_Char", 0.05, 0.002, mark_m, coll, Mh,
               centre + fn * (DEPTH / 2 + 0.0012))
    log("collar + tag built")


# --------------------------------------------------------------------------
# stage (same as pomeranian)
# --------------------------------------------------------------------------
BG = hexcol("#C9B49C")


def build_stage(stage, cam_cfg):
    m = material("Backdrop", BG, rough=1.0, spec=0.1)
    nt = m.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.interpolation_type = "SMOOTHSTEP"
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 3.5
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[6].default_value = hexcol("#D2BFA8")
    mix.inputs[7].default_value = hexcol("#C3AD94")
    nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], nt.nodes["Principled BSDF"].inputs["Base Color"])
    me = bpy.data.meshes.new("Cove")
    bm = bmesh.new()
    rings, segs, R0, R1 = 180, 128, 1.4, 16.0
    grid = []
    for i in range(rings + 1):
        r = R1 * i / rings
        z = 0.0 if r < R0 else 0.075 * (r - R0) ** 2
        row = []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            row.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
            if i == 0:
                break
        grid.append(row)
    for i in range(1, rings + 1):
        for j in range(segs):
            j2 = (j + 1) % segs
            if i == 1:
                bm.faces.new((grid[0][0], grid[1][j], grid[1][j2]))
            else:
                bm.faces.new((grid[i - 1][j], grid[i][j], grid[i][j2], grid[i - 1][j2]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    smooth_mesh(me)
    me.materials.append(m)
    link(bpy.data.objects.new("Cove", me), stage)

    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    bgn = world.node_tree.nodes["Background"]
    bgn.inputs["Color"].default_value = hexcol("#E8DCCB")
    bgn.inputs["Strength"].default_value = 0.25
    bpy.context.scene.world = world

    lights = {}
    for nm, energy, size, col in (("Key", 480, 2.6, (1.0, 0.95, 0.88)),
                                  ("Fill", 90, 3.2, (0.92, 0.95, 1.0)),
                                  ("Rim", 520, 1.6, (1.0, 0.96, 0.9)),
                                  ("Top", 50, 3.0, (1.0, 1.0, 1.0))):
        ld = bpy.data.lights.new(nm, "AREA")
        ld.energy, ld.size, ld.color = energy, size, col
        lights[nm] = link(bpy.data.objects.new(nm, ld), stage)

    D = cam_cfg.get("dist", 3.7)
    tz = cam_cfg.get("tz", 0.45)
    k = D / 3.7
    cams = {}
    for name, loc, tgt in (("front", (0, -D, tz + 0.60 * k), (0, -0.02, tz)),
                           ("side", (D, -0.20, tz + 0.50 * k), (0, 0.0, tz)),
                           ("back", (0, D, tz + 0.65 * k), (0, 0.04, tz))):
        cd = bpy.data.cameras.new("Cam_" + name)
        cd.lens = 80
        o = link(bpy.data.objects.new("Cam_" + name, cd), stage)
        o.location = loc
        o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cams[name] = (o, Vector(tgt))
    return cams, lights


def place_rig(lights, cam_loc, target):
    d = Vector((cam_loc.x - target.x, cam_loc.y - target.y, 0)).normalized()
    side = Vector((d.y, -d.x, 0))

    def aim(o, loc, at):
        o.location = loc
        o.rotation_euler = (Vector(at) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    t = target
    aim(lights["Key"], t + d * 2.6 - side * 2.0 + Vector((0, 0, 2.4)), t + Vector((0, 0, 0.1)))
    aim(lights["Fill"], t + d * 2.8 + side * 2.4 + Vector((0, 0, 0.6)), t)
    aim(lights["Rim"], t - d * 1.7 + side * 0.6 + Vector((0, 0, 1.5)), t + Vector((0, 0, 0.2)))
    aim(lights["Top"], t + Vector((0, 0, 3.2)), t)


def setup_render():
    sc = bpy.context.scene
    sc.render.resolution_x = sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = float(os.environ.get("PET_EXPOSURE", -0.35))
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.samples = SAMPLES
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    try:
        cy.use_denoising = True
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        cy.use_denoising = False
    cy.max_bounces = 6
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 2
    cy.transparent_max_bounces = 8
    log(f"engine CYCLES CPU, {RES}px, {SAMPLES} samples, "
        f"denoise={cy.use_denoising}, mode={'FULL' if FULL else 'PREVIEW'}")


def export_glb(pet, path, budget):
    meshes = [o for o in pet.objects if o.type == "MESH"]
    saved = []
    for o in meshes:
        for md in o.modifiers:
            if md.type == "SUBSURF" and md.levels > 0 and o.name != "Collar":
                saved.append((md, md.levels))
                md.levels = 0
    dg = bpy.context.evaluated_depsgraph_get()

    def tris(o):
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        n = sum(len(p.vertices) - 2 for p in me.polygons)
        ev.to_mesh_clear()
        return n
    counts = {o.name: tris(o) for o in meshes}
    total = sum(counts.values())
    big = [o for o in meshes if o.name.startswith(BIG_PREFIXES)]
    big_tris = sum(counts[o.name] for o in big)
    small = total - big_tris
    mods = []
    if total > budget and big_tris:
        ratio = min(1.0, max(0.05, (budget - small) / big_tris))
        for o in big:
            md = o.modifiers.new("Decimate", "DECIMATE")
            md.ratio = ratio
            mods.append((o, md))
        log(f"decimating {len(big)} fur meshes: {total} tris "
            f"(small {small}) -> ratio {ratio:.3f}")
    bpy.ops.object.select_all(action="DESELECT")
    for o in pet.objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB",
                              use_selection=True, export_apply=True,
                              export_cameras=False, export_lights=False)
    dg = bpy.context.evaluated_depsgraph_get()
    final = sum(tris(o) for o in meshes)
    for o, md in mods:
        o.modifiers.remove(md)
    for md, lv in saved:
        md.levels = lv
    bpy.ops.object.select_all(action="DESELECT")
    log(f"wrote {path} ({os.path.getsize(path) / 1e6:.2f} MB, ~{final} tris)")
    return path


# --------------------------------------------------------------------------
def build_pet(cfg, out_dir):
    species = cfg["species"]
    _TAG[0] = species
    reset_scene()
    sc = bpy.context.scene
    pet = bpy.data.collections.new(species.capitalize())
    stage = bpy.data.collections.new("Stage")
    sc.collection.children.link(pet)
    sc.collection.children.link(stage)

    log(f"building {species} ...")
    rng = random.Random(cfg.get("seed", 7))
    M = make_materials(cfg)
    fur, paws, head = build_fur(cfg, M, pet, rng)
    surf = Surf(fur)
    build_tail(cfg.get("tail"), M, pet, rng)
    build_ears(cfg, surf, M, pet, head)
    on_face = build_face(cfg, surf, M, pet)
    build_toes(surf, M, pet, paws)
    build_extras(cfg, surf, M, pet, on_face, paws)
    build_collar(cfg, surf, pet)
    leftovers = [o.name for o in pet.objects if o.name.startswith("_p_")
                 or o.name.startswith("_f")]
    if leftovers:
        log("WARNING: unfused temp parts:", leftovers[:10])
    for o in pet.objects:
        o.select_set(False)

    log("building stage ...")
    cams, lights = build_stage(stage, cfg.get("camera", {}))
    setup_render()

    outputs = []
    prefix = "render" if FULL else "preview"
    for name in VIEWS:
        if name not in cams:
            log(f"unknown view {name!r}, skipped")
            continue
        cam, tgt = cams[name]
        sc.camera = cam
        place_rig(lights, cam.location, tgt)
        path = os.path.join(out_dir, f"{prefix}_{name}.png")
        sc.render.filepath = path
        log(f"rendering {name} ...")
        bpy.ops.render.render(write_still=True)
        log(f"wrote {path}")
        outputs.append(path)

    if FULL:
        outputs.append(export_glb(pet, os.path.join(out_dir, f"{species}.glb"),
                                  TRI_BUDGET))
        outputs.append(export_glb(pet, os.path.join(out_dir, f"{species}-lite.glb"),
                                  TRI_BUDGET_LITE))

    if "--save-blend" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, f"{species}.blend"))

    missing = [p for p in outputs if not os.path.isfile(p) or os.path.getsize(p) == 0]
    for p in outputs:
        if p not in missing:
            log(f"OK {os.path.basename(p)} {os.path.getsize(p) / 1024:.0f} KB")
    if missing:
        log("MISSING OUTPUTS:", missing)
        sys.exit(1)
    log("done.")
