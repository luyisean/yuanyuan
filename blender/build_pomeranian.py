"""Procedural sitting 'cotton-ball' Pomeranian (original, cute-first design).

Run (headless, Blender 4.2 LTS, Cycles CPU):
    blender -b --factory-startup -P build_pomeranian.py            # preview
    POM_FULL=1 blender -b --factory-startup -P build_pomeranian.py # final

Preview (default, POM_PREVIEW=1): 640px, ~32 samples ->
    preview_front.png / preview_side.png / preview_back.png
Full (POM_FULL=1): 900px, ~160 samples ->
    render_front.png / render_side.png / render_back.png + pomeranian.glb

Coordinate convention: Z up, the dog faces -Y, sits on z = 0.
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

HERE = os.path.dirname(os.path.abspath(__file__))
FULL = os.environ.get("POM_FULL") == "1"
PREVIEW = not FULL
RES = 900 if FULL else 640
SAMPLES = int(os.environ.get("POM_SAMPLES", 160 if FULL else 32))
TRI_BUDGET = 140_000
T0 = time.time()


def log(*a):
    print(f"[pom {time.time() - T0:6.1f}s]", *a, flush=True)


# --------------------------------------------------------------------------
# utilities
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
    """Flocked / plush feel: fine high-frequency noise + clumpy voronoi
    tufts drive bump; broad noise varies roughness and adds a very slight
    warm shading variation.  Object-space coordinates -> no UV seams.
    Render-only; glTF keeps the flat base values."""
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
    # height = fine*0.6 + tuftDistance*0.4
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
    # subtle colour variation: base * (0.94 .. 1.0) driven by broad noise
    base = tuple(b.inputs["Base Color"].default_value)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[6].default_value = base                     # A
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = (0.93, 0.92, 0.90, 1)
    cr.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(m2.outputs["Value"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], mix.inputs[7])        # B
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    return m


def soft_decal_material(name, color, alpha=0.75):
    """Pink blush: colour fades to transparent toward the decal rim
    (radial gradient in object space)."""
    m = material(name, color, rough=0.85)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    # generated coords 0..1 -> radial distance in the x/z plane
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
        self.rot = rot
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
    """n roughly evenly spread unit vectors (Fibonacci sphere)."""
    ga = math.pi * (3 - math.sqrt(5))
    out = []
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append(Vector((r * math.cos(ga * i), r * math.sin(ga * i), z)))
    return out


def scatter_fluff(prefix, e, n, rmin, rmax, mat, coll, rng, others=(),
                  skip=None, lift=0.25, scale_fn=None, squash=0.75):
    """Cotton-ball tufts: small spheres centred just inside the surface of
    ellipsoid `e`.  After voxel fusion they give a soft scalloped cloud
    silhouette.  Points buried inside `others` (or rejected by skip(u, p))
    are dropped.  Each tuft protrudes r*(lift+0.45) above the surface;
    `squash` flattens it along the normal (lower = softer scallop)."""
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


def merge_remesh(name, objs, mat, coll, voxel=0.006, smooth=8, factor=0.5):
    """Fuse same-material parts into one watertight surface (voxel remesh of
    the union + light Laplacian smooth) -> no sphere-on-sphere seams."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in objs:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(o.matrix_world)
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    for o in objs:
        me = o.data
        bpy.data.objects.remove(o)
        if me.users == 0:
            bpy.data.meshes.remove(me)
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
    log(f"fused {name}: {len(objs)} parts -> {len(new.polygons)} faces")
    return obj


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
    smooth_mesh(me)
    return link(bpy.data.objects.new(name, me), coll)


def align_rot(normal, spin_deg=0.0):
    """Euler rotating local -Y onto `normal`, then spinning around it."""
    q = Vector((0, -1, 0)).rotation_difference(normal)
    if spin_deg:
        q = Quaternion(normal, math.radians(spin_deg)) @ q
    return q.to_euler()


class Surf:
    """Ray-cast helper on the real fused fur mesh."""

    def __init__(self, obj):
        bpy.context.view_layer.update()
        self.bvh = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())

    def hit(self, origin, direction):
        loc, n, _, _ = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized())
        return loc

    def hit_n(self, origin, direction):
        loc, n, _, _ = self.bvh.ray_cast(Vector(origin), Vector(direction).normalized())
        if n is not None and n.dot(direction) < 0:
            n = -n
        return loc, n

    def front(self, x, z, d=0.012):
        """Point on the fur seen from the front (-Y) + finite-diff normal."""
        f = lambda a, b: self.hit((a, -3.0, b), (0, 1, 0))
        p = f(x, z)
        px, mx = f(x + d, z), f(x - d, z)
        pz, mz = f(x, z + d), f(x, z - d)
        n = (px - mx).cross(pz - mz).normalized()
        if n.y > 0:
            n = -n
        return p, n


# --------------------------------------------------------------------------
# the pomeranian
# --------------------------------------------------------------------------
FUR = hexcol("#EFE5D6")        # warm creamy off-white (never pure white)
EAR = hexcol("#EADBC6")        # barely warmer cream: small ears just separate
HEAD_DZ = -0.02                # head + face + ears sit slightly lower
FONT_CANDIDATES = (
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
)


def frame_euler(y_axis, z_axis):
    """Euler whose local +Y = y_axis and local +Z ~ z_axis (orthonormalised)."""
    y = Vector(y_axis).normalized()
    z = (Vector(z_axis) - y * y.dot(z_axis)).normalized()
    x = y.cross(z)
    return Matrix((x, y, z)).transposed().to_euler()


def heart_mesh(name, size, depth, mat, coll, M, loc):
    """Flat extruded heart (classic parametric outline) in the local XZ plane,
    front face toward local -Y.  M = 3x3 orientation matrix."""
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


def build_collar(surf, coll):
    """(#6) Red collar with little white hearts + a round gold tag engraved
    with 圓 (Yuanyuan = 'round').  The band follows the real fused fur at
    the neck (rays cast from inside the neck outward), slightly sunk in."""
    red_m = material("Collar_Red", hexcol("#A8001A"), rough=0.5, sheen=0.0,
                     spec=0.35)
    white_m = material("Collar_Heart", hexcol("#FFFFFF"), rough=0.4,
                       emission=0.25)
    gold_m = material("Tag_Gold", hexcol("#D9B25C"), rough=0.28, metal=0.9)
    ink_m = material("Tag_Engrave", hexcol("#4A2C14"), rough=0.5)

    N = 96
    z_front, z_back = 0.285, 0.365
    axis = Vector((0, -0.04, 0))
    raw = []
    for i in range(N):
        th = 2 * math.pi * i / N
        d = Vector((math.sin(th), -math.cos(th), 0))
        z = z_front + (z_back - z_front) * (1 - math.cos(th)) / 2
        o = Vector((axis.x, axis.y, z))
        loc, nrm = surf.hit_n(o, d)
        r = (loc - o).length if loc is not None else 0.2
        r = min(r, 0.33)
        raw.append((o, d, r, nrm if nrm is not None else d))
    sec = []
    for i in range(N):
        # circular moving average -> smooth band, no fluff wobble
        rr = sum(raw[(i + k) % N][2] for k in range(-3, 4)) / 7
        nn = Vector((0, 0, 0))
        for k in range(-3, 4):
            nn += raw[(i + k) % N][3]
        o, d = raw[i][0], raw[i][1]
        n = (nn.normalized() * 0.4 + d * 0.6).normalized()
        c = o + d * (rr + 0.006)          # sit proud of the fluff
        a = (Vector((0, 0, 1)) - n * n.z).normalized()
        sec.append((c, n, a))
    W, TI, TO = 0.029, 0.010, 0.010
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

    # white hearts around the band (front-centre left free for the tag)
    for k in range(12):
        deg = 20 + k * 320 / 11
        i = int(round(deg / 360 * N)) % N
        c, n, a = sec[i]
        t = (-n).cross(a).normalized()
        a2 = t.cross(-n).normalized()
        M = Matrix((t, -n, a2)).transposed()
        heart_mesh(f"Collar_Heart_{k}", 0.047, 0.006, white_m, coll, M,
                   c + n * (TO + 0.002) - a2 * 0.020)

    # tag: little bail + round gold disc hanging at the front
    c0, n0, a0 = sec[0]
    bottom = c0 + n0 * 0.004 - a0 * W * 0.8
    ellipsoid("Tag_Bail", bottom + Vector((0, -0.006, -0.008)),
              (0.008, 0.005, 0.012), gold_m, coll, seg=16, rings=8)
    R_TAG, DEPTH = 0.044, 0.007
    tilt = math.radians(76)                      # face the (raised) camera
    rot = Euler((tilt, 0, 0), "XYZ")
    fn = rot.to_matrix() @ Vector((0, 0, 1))     # disc front normal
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

    font_path = next((p for p in FONT_CANDIDATES if os.path.isfile(p)), None)
    if not font_path:
        log("WARNING: no CJK font found, tag left blank")
        return
    cu = bpy.data.curves.new("TagChar", "FONT")
    cu.body = "圓"
    cu.font = bpy.data.fonts.load(font_path)
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    cu.size = 0.066
    cu.extrude = 0.0007
    tmp = bpy.data.objects.new("TagChar_crv", cu)
    bpy.context.scene.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    tme = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    tme.materials.clear()
    tme.materials.append(ink_m)
    ch = link(bpy.data.objects.new("Tag_Char", tme), coll)
    # inlaid "engraving": dark glyph sitting just at the disc face
    ch.location = centre + fn * (DEPTH / 2 + 0.0001)
    ch.rotation_euler = rot
    log(f"collar + tag built (font {os.path.basename(font_path)})")


def build_pom(coll):
    rng = random.Random(7)
    fur = add_plush_detail(material("Fur_Cream", FUR, rough=0.9,
                                    spec=0.25, sheen=0.5), bump=0.28)
    ear_m = add_plush_detail(material("Fur_Ear", EAR, rough=0.9,
                                      spec=0.25, sheen=0.5), bump=0.28)
    inner_m = material("Ear_Inner", hexcol("#F0B4B2"), rough=0.75)
    eye_m = material("Eye", hexcol("#1A0D08"), rough=0.05, spec=0.45)
    pupil_m = material("Pupil", hexcol("#0B0503"), rough=0.05, spec=0.6)
    hl_m = material("Eye_Highlight", hexcol("#FFFFFF"), rough=0.2, emission=2.5)
    nose_m = material("Nose", hexcol("#2A1A14"), rough=0.3, spec=0.5)
    mouth_m = material("Mouth_Line", hexcol("#5B3A30"), rough=0.6)
    blush_m = soft_decal_material("Blush", hexcol("#F3A3A8"), alpha=0.6)
    bow_m = material("Bow_Pink", hexcol("#F28FAA"), rough=0.35, sheen=0.4,
                     spec=0.5)

    F = []      # fur parts to fuse
    HZ = HEAD_DZ

    # ---------------- proportions -----------------------------------
    head_e = Ell((0, -0.07, 0.60 + HZ), (0.30, 0.265, 0.288))
    # (#2) wide, deep lower face: apple-shaped, no chin taper
    jowl_e = Ell((0, -0.16, 0.465 + HZ), (0.275, 0.175, 0.165))
    body_e = Ell((0, 0.06, 0.165), (0.22, 0.19, 0.16), rot=(-8, 0, 0))
    butt_e = Ell((0, 0.11, 0.105), (0.25, 0.18, 0.105))
    ruff_e = Ell((0, -0.085, 0.25), (0.235, 0.15, 0.155))
    belly_e = Ell((0, -0.06, 0.13), (0.19, 0.13, 0.12))

    # (#5) tail: a fat spiral sweeping from the rump up the back, over the
    # top and hooking forward, wrapped around a core ball -> a round pompom
    # from behind (no column, no donut hole), a visible curl in profile.
    TC = Vector((0, 0.30, 0.37))
    tail_core = Ell(TC, (0.20, 0.13, 0.13))
    tail_es = []
    steps = 22
    for k in range(steps + 1):
        t = k / steps
        phi = math.radians(242 + (548 - 242) * t)
        R = 0.205 - 0.035 * t
        side = 0.13 * max(0.0, (t - 0.55) / 0.45) ** 1.5
        p = TC + Vector((side, R * math.cos(phi), R * math.sin(phi)))
        if t < 0.35:
            r = 0.07 + (0.128 - 0.07) * t / 0.35
        elif t < 0.75:
            r = 0.128
        else:
            r = 0.128 - (0.128 - 0.078) * (t - 0.75) / 0.25
        tail_es.append(Ell(p, (r * 1.35, r, r)))

    for nm, e in (("Head", head_e), ("Jowl", jowl_e), ("Body", body_e),
                  ("Butt", butt_e), ("Ruff", ruff_e), ("Belly", belly_e),
                  ("TailCore", tail_core)):
        F.append(ell_obj(nm, e, fur, coll))
    for i, e in enumerate(tail_es):
        F.append(ell_obj(f"Tail_{i}", e, fur, coll, seg=20, rings=10))

    paw_pts = []
    for s in (-1, 1):
        t = "L" if s > 0 else "R"
        F.append(ellipsoid(f"FrontLeg_{t}", (s * 0.085, -0.11, 0.09),
                           (0.066, 0.064, 0.09), fur, coll))
        paw = (s * 0.088, -0.17, 0.036)
        F.append(ellipsoid(f"FrontPaw_{t}", paw, (0.072, 0.08, 0.042), fur, coll))
        paw_pts.append((t, paw))
        F.append(ellipsoid(f"Haunch_{t}", (s * 0.16, 0.04, 0.10),
                           (0.115, 0.15, 0.10), fur, coll, rot=(-15, 0, 0)))
        F.append(ellipsoid(f"HindPaw_{t}", (s * 0.2, -0.085, 0.032),
                           (0.06, 0.08, 0.034), fur, coll, rot=(0, 0, s * 12)))

    # (#1) muzzle: short, wide, blunt pad barely in front of the face
    muz_c = Vector((0, -0.318, 0.478 + HZ))
    F.append(ellipsoid("Muzzle", muz_c, (0.105, 0.056, 0.07), fur, coll))
    # (#2) full cheeks melting into the head
    for s in (-1, 1):
        F.append(ellipsoid(f"Cheek_{s}", (s * 0.15, -0.20, 0.475 + HZ),
                           (0.155, 0.135, 0.135), fur, coll))

    # ---------------- (#7) finer, denser cotton fluff ------------------
    face_dir = Vector((0, -1, -0.30)).normalized()

    def face_ring(u):
        return 0.35 < u.dot(face_dir) <= 0.70

    def head_scale(u, p):
        return 1.0 + 0.15 * max(0.0, u.z)

    F += scatter_fluff("HFluffRing", head_e, 330, 0.036, 0.046, fur, coll, rng,
                       skip=lambda u, p: not face_ring(u), lift=0.28,
                       squash=0.8)
    F += scatter_fluff("HFluff", head_e, 300, 0.046, 0.058, fur, coll, rng,
                       skip=lambda u, p: u.dot(face_dir) > 0.35,
                       scale_fn=head_scale, lift=0.16, squash=0.72)
    F += scatter_fluff("JFluff", jowl_e, 120, 0.036, 0.046, fur, coll, rng,
                       others=[head_e],
                       skip=lambda u, p: u.y < -0.55 and abs(u.x) < 0.6,
                       lift=0.2, squash=0.75)
    F += scatter_fluff("BFluff", body_e, 140, 0.042, 0.054, fur, coll, rng,
                       others=[head_e], lift=0.14, squash=0.72)
    F += scatter_fluff("RFluff", ruff_e, 120, 0.04, 0.05, fur, coll, rng,
                       others=[head_e, jowl_e], lift=0.2, squash=0.78)
    F += scatter_fluff("BtFluff", butt_e, 100, 0.042, 0.054, fur, coll, rng,
                       skip=lambda u, p: p.z < 0.03, lift=0.14, squash=0.72)
    F += scatter_fluff("TcFluff", tail_core, 40, 0.04, 0.05, fur, coll, rng,
                       others=tail_es, lift=0.16, squash=0.72)
    for i, e in enumerate(tail_es[::2]):
        F += scatter_fluff(f"TFluff{i}", e, 20, e.r.y * 0.36, e.r.y * 0.46, fur,
                           coll, rng, lift=0.18, squash=0.72,
                           others=[x for x in tail_es if x is not e] + [tail_core])

    log(f"fur parts: {len(F)}")
    fur_obj = merge_remesh("Pom_Fur", F, fur, coll, voxel=0.006, smooth=10,
                           factor=0.5)
    surf = Surf(fur_obj)

    # ---------------- (#4) small ears, mostly buried in the crown fluff --
    for s in (-1, 1):
        t = "L" if s > 0 else "R"
        base = surf.hit((s * 0.185, -0.05, 1.6), (0, 0, -1))
        out = Vector((s * 0.75, -0.12, 1.0)).normalized()
        fr = (Vector((0, -1, 0)) - out * out.dot(Vector((0, -1, 0)))).normalized()
        rot = frame_euler(-fr, out)
        parts = []
        for k in range(7):
            f = k / 6
            c = base + out * (-0.065 + 0.072 * f)
            r = 0.056 * (1 - f) + 0.036 * f
            parts.append(ellipsoid(f"Ear{t}_{k}", c, (r, r * 0.55, r), ear_m,
                                   coll, rot=rot, seg=20, rings=10, subsurf=0))
        merge_remesh(f"Pom_Ear_{t}", parts, ear_m, coll, voxel=0.004,
                     smooth=6, factor=0.5)
        # a bit of pink inner ear on the front face, near the tip
        fa = (0.0 + 0.065) / 0.072
        ra = 0.056 * (1 - fa) + 0.036 * fa
        ellipsoid(f"EarInner_{t}", base + out * 0.0 + fr * (ra * 0.55 * 0.82),
                  (ra * 0.5, 0.004, ra * 0.95), inner_m, coll, rot=rot,
                  subsurf=1)

    # ---------------- face -----------------------------------------
    # (FB4) bigger, fully round, innocent eyes: the whole circular outline
    # sits in front of the fur (no fluff clipping the upper rim into an
    # almond), no roll tilt, round watery highlights.
    EYE_X, EYE_Z, ER, ED, EYE_TILT = 0.105, 0.550 + HZ, 0.056, 0.022, 0.25
    for s in (-1, 1):
        t = "L" if s > 0 else "R"
        p, n = surf.front(s * EYE_X, EYE_Z)
        look = (n + Vector((0, -1.6, 0))).normalized()
        # tip the eye to face slightly up so its rim plane follows the cupped
        # cheek/muzzle below it (lower rim comes forward, upper rim back)
        look = (look + Vector((0, 0, EYE_TILT))).normalized()
        rot = align_rot(look)
        R = rot.to_matrix()
        # push the eye out until its equator (= round silhouette) clears
        # the fur all around the rim; clamp so it never pops out too far
        ax, az = R @ Vector((1, 0, 0)), R @ Vector((0, 0, 1))
        rim = []
        for k in range(24):
            a = 2 * math.pi * k / 24
            q = p + (ax * math.cos(a) + az * math.sin(a)) * (ER * 0.97)
            h = surf.hit(q + look * 0.3, -look)
            if h is not None:
                rim.append((h - p).dot(look))
        lift = min(max(max(rim, default=0.0) + 0.002, -0.004), 0.024)
        c = p + look * lift
        log(f"eye {t}: rim max {max(rim, default=0.0):+.4f}, lift {lift:+.4f}")

        def dome(x, z, extra=0.004):
            """local point on the front of the eye dome at (x, z)."""
            k = max(0.0, 1 - (x * x + z * z) / (ER * ER))
            return Vector((x, -(ED * math.sqrt(k)) - extra, z))

        ellipsoid(f"Eye_{t}", c, (ER, ED, ER), eye_m, coll, rot=rot,
                  subsurf=2)
        # big, near-black pupil -> no bright brown iris ring
        ellipsoid(f"Pupil_{t}", c + R @ Vector((0, -0.0115, 0)),
                  (0.046, 0.0155, 0.046), pupil_m, coll, rot=rot, subsurf=2)
        # same light direction for both eyes: big round upper-left,
        # small round lower-right
        ellipsoid(f"EyeHL_{t}", c + R @ dome(-0.018, 0.020),
                  (0.0165, 0.004, 0.0165), hl_m, coll, rot=rot, seg=20,
                  rings=10)
        ellipsoid(f"EyeHL2_{t}", c + R @ dome(0.019, -0.021),
                  (0.0075, 0.003, 0.0075), hl_m, coll, rot=rot, seg=12,
                  rings=6)

        # blush on the fullest part of the cheek
        bp, bn = surf.front(s * 0.185, 0.478 + HZ)
        ellipsoid(f"Blush_{t}", bp + bn * 0.003, (0.044, 0.004, 0.028),
                  blush_m, coll, rot=align_rot(bn, s * 10), subsurf=1)

    # (#1) small nose sitting close to the face, on top of the blunt muzzle
    np_, nn = surf.front(0, 0.506 + HZ)
    ellipsoid("Nose", np_ + nn * 0.003, (0.022, 0.014, 0.016), nose_m, coll,
              rot=align_rot(nn), subsurf=2)
    ellipsoid("Nose_Shine", np_ + nn * 0.016 + Vector((-0.006, 0, 0.006)),
              (0.006, 0.003, 0.0035), hl_m, coll, rot=align_rot(nn),
              seg=12, rings=6)

    # small "w" mouth right under the nose
    def on_face(x, z, lift=0.0025):
        p, n = surf.front(x, z + HZ, d=0.006)
        return p + n * lift
    tube("Mouth_Philtrum", [on_face(0, 0.492), on_face(0, 0.486),
                            on_face(0, 0.479)], 0.003, mouth_m, coll)
    for s in (-1, 1):
        tube(f"Mouth_{s}", [on_face(0, 0.479), on_face(s * 0.008, 0.473),
                            on_face(s * 0.016, 0.473), on_face(s * 0.022, 0.480)],
             0.003, mouth_m, coll)

    # toe lines on front paws
    for t, (x, y, z) in paw_pts:
        for k in (-1, 1):
            a = surf.hit((x + k * 0.018, -3, 0.045), (0, 1, 0))
            b = surf.hit((x + k * 0.019, -3, 0.018), (0, 1, 0))
            if a is not None and b is not None:
                tube(f"Toe_{t}{k}", [a + Vector((0, -0.002, 0)),
                                     (a + b) / 2 + Vector((0, -0.003, 0)),
                                     b + Vector((0, -0.002, 0))],
                     0.0028, mouth_m, coll)

    # (#6) collar + tag
    build_collar(surf, coll)

    # ---------------- small pink bow by the left ear (dog's left = +X) --
    BS = 0.62
    bp_, bn_ = surf.front(0.235, 0.775 + HZ)
    bc = bp_ + bn_ * 0.012
    tilt = -28
    Ry = Matrix.Rotation(math.radians(tilt), 3, "Y")
    for k in (-1, 1):
        ellipsoid(f"Bow_Lobe_{k}", bc + Ry @ Vector((k * 0.047 * BS, 0.004, 0)),
                  (0.046 * BS, 0.02 * BS, 0.032 * BS), bow_m, coll,
                  rot=(0, tilt + k * 15, 0), subsurf=2)
        ellipsoid(f"Bow_Tail_{k}", bc + Ry @ Vector((k * 0.018 * BS, 0.0, -0.04 * BS)),
                  (0.012 * BS, 0.008 * BS, 0.03 * BS), bow_m, coll,
                  rot=(0, tilt - k * 28, 0), subsurf=2)
    ellipsoid("Bow_Knot", bc + Vector((0, -0.01 * BS, 0)),
              (0.019 * BS, 0.016 * BS, 0.021 * BS), bow_m, coll, subsurf=2)

    for o in coll.objects:
        o.select_set(False)
    return fur_obj


# --------------------------------------------------------------------------
# stage: seamless warm cove, camera-relative light rig, cameras
# --------------------------------------------------------------------------
BG = hexcol("#C9B49C")         # warm beige / warm grey, darker than the fur


def build_stage(stage):
    # bowl-shaped infinity cove -> seamless backdrop from every view.
    # (#6) The floor starts curving up close to the dog and rises gently
    # over a long distance (dense rings), so the floor->wall transition is a
    # soft gradient instead of a hard horizon line behind the body.
    m = material("Backdrop", BG, rough=1.0, spec=0.1)
    # very soft vertical tint: floor a touch lighter, wall a touch deeper,
    # blended over several units of height -> hides any residual crease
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
    mix.inputs[6].default_value = hexcol("#D2BFA8")       # floor
    mix.inputs[7].default_value = hexcol("#C3AD94")       # wall
    nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], nt.nodes["Principled BSDF"].inputs["Base Color"])
    me = bpy.data.meshes.new("Cove")
    bm = bmesh.new()
    rings, segs, R0, R1 = 180, 128, 1.4, 16.0
    grid = []
    for i in range(rings + 1):
        r = R1 * i / rings
        # C1-smooth: flat, then a long shallow quadratic rise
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

    cams = {}
    for name, loc, tgt in (("front", (0, -3.7, 1.05), (0, -0.02, 0.45)),
                           ("side", (3.7, -0.20, 0.95), (0, 0.0, 0.45)),
                           ("back", (0, 3.7, 1.10), (0, 0.04, 0.45))):
        cd = bpy.data.cameras.new("Cam_" + name)
        cd.lens = 80
        o = link(bpy.data.objects.new("Cam_" + name, cd), stage)
        o.location = loc
        o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cams[name] = (o, Vector(tgt))
    return cams, lights


def place_rig(lights, cam_loc, target):
    """Key upper-left of camera, fill right, rim behind the dog toward the
    camera (separates the white fur from the backdrop), soft top."""
    d = Vector((cam_loc.x - target.x, cam_loc.y - target.y, 0)).normalized()
    side = Vector((d.y, -d.x, 0))         # camera-left when looking at dog...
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
    sc.view_settings.exposure = float(os.environ.get("POM_EXPOSURE", -0.35))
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


def export_glb(pet):
    meshes = [o for o in pet.objects if o.type == "MESH"]
    # small parts (eyes, nose, bow, tag ...) export at base resolution: their
    # 32x16 spheres shade smoothly already; subsurf only matters for renders
    saved = []
    for o in meshes:
        for md in o.modifiers:
            if md.type == "SUBSURF" and md.levels > 0 and o.name != "Collar":
                saved.append((md, md.levels))
                md.levels = 0
    dg = bpy.context.evaluated_depsgraph_get()

    def tris(o):
        me = o.evaluated_get(dg).to_mesh()
        n = sum(len(p.vertices) - 2 for p in me.polygons)
        o.evaluated_get(dg).to_mesh_clear()
        return n
    counts = {o.name: tris(o) for o in meshes}
    total = sum(counts.values())
    big = [o for o in meshes if o.name.startswith("Pom_")]
    big_tris = sum(counts[o.name] for o in big)
    small = total - big_tris
    mods = []
    if total > TRI_BUDGET and big_tris:
        ratio = max(0.05, (TRI_BUDGET - small) / big_tris)
        for o in big:
            md = o.modifiers.new("Decimate", "DECIMATE")
            md.ratio = ratio
            mods.append((o, md))
        log(f"decimating fur meshes: {total} tris -> ratio {ratio:.3f}")
    bpy.ops.object.select_all(action="DESELECT")
    for o in pet.objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    glb = os.path.join(HERE, "pomeranian.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB",
                              use_selection=True, export_apply=True,
                              export_cameras=False, export_lights=False)
    dg = bpy.context.evaluated_depsgraph_get()
    final = sum(tris(o) for o in meshes)
    for o, md in mods:
        o.modifiers.remove(md)
    for md, lv in saved:
        md.levels = lv
    log(f"wrote {glb} ({os.path.getsize(glb) / 1e6:.2f} MB, ~{final} tris)")
    return glb


# --------------------------------------------------------------------------
def main():
    reset_scene()
    sc = bpy.context.scene
    pet = bpy.data.collections.new("Pomeranian")
    stage = bpy.data.collections.new("Stage")
    sc.collection.children.link(pet)
    sc.collection.children.link(stage)

    log("building pomeranian ...")
    build_pom(pet)
    log("building stage ...")
    cams, lights = build_stage(stage)
    setup_render()

    outputs = []
    prefix = "render" if FULL else "preview"
    for name in ("front", "side", "back"):
        cam, tgt = cams[name]
        sc.camera = cam
        place_rig(lights, cam.location, tgt)
        path = os.path.join(HERE, f"{prefix}_{name}.png")
        sc.render.filepath = path
        log(f"rendering {name} ...")
        bpy.ops.render.render(write_still=True)
        log(f"wrote {path}")
        outputs.append(path)

    outputs.append(export_glb(pet))       # preview mode exports too

    if "--save-blend" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "pomeranian.blend"))

    missing = [p for p in outputs if not os.path.isfile(p) or os.path.getsize(p) == 0]
    for p in outputs:
        if p not in missing:
            log(f"OK {os.path.basename(p)} {os.path.getsize(p) / 1024:.0f} KB")
    if missing:
        log("MISSING OUTPUTS:", missing)
        sys.exit(1)
    log("done.")


if __name__ == "__main__":
    main()
