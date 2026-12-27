"""Blender scene. Runs in its own process: python -m synthlete.render.blender <clip folder>

Synthlete axes are X = athlete's left, Y = up, Z = forward. Blender axes are X = left, Y = backward, Z = up.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy  # first: it makes bmesh and mathutils importable
import bmesh
import numpy as np
from mathutils import Matrix, Vector

sys.path.append(str(Path(__file__).resolve().parents[1]))
from cameras import between  # noqa: E402

SKIN = {"very_light": (.80, .55, .44), "light": (.62, .38, .27), "medium": (.40, .22, .13), "dark": (.17, .085, .048), "very_dark": (.060, .030, .018)}
HAIR = {"black": (.012, .009, .008), "brown": (.075, .036, .017), "blond": (.46, .29, .11), "red": (.30, .075, .018), "grey": (.33, .33, .34)}
LENS = {"smoke": (.015, .016, .020), "orange": (.85, .22, .02), "blue": (.03, .16, .75), "green": (.05, .50, .16), "pink": (.75, .08, .30)}
SHOES = {"white": ((.74, .74, .75), (.10, .10, .11)), "black": ((.03, .03, .035), (.55, .55, .56)), "red": ((.55, .035, .03), (.80, .80, .78)), "blue": ((.03, .12, .45), (.80, .80, .78)), "yellow": ((.62, .72, .04), (.05, .05, .06)), "orange": ((.75, .19, .03), (.05, .06, .20))}
OUTFIT = {
    "black": {"jersey": (.018, .018, .022), "band": (.55, .56, .58), "shorts": (.012, .012, .015)},
    "white": {"jersey": (.80, .80, .82), "band": (.08, .13, .35), "shorts": (.015, .015, .02)},
    "bright": {"jersey": (.72, .09, .03), "band": (.85, .70, .06), "shorts": (.015, .015, .02)},
    "long_sleeves": {"jersey": (.03, .12, .30), "band": (.75, .78, .80), "shorts": (.012, .012, .015), "sleeve": 2.},
}
PAINT = {"black": (.012, .012, .014), "white": (.78, .78, .80), "red": (.50, .015, .012), "blue": (.012, .07, .36), "green": (.02, .20, .10)}
B = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)          # Synthlete to Blender


def to_blender(a):
    return np.asarray(a, float) @ B.T


def pose(rotation, position) -> Matrix:
    """4x4 Blender matrix of a rotation and a position given in Synthlete axes."""
    r, t = B @ rotation @ B.T, to_blender(position)
    return Matrix([[*r[i], t[i]] for i in range(3)] + [[0, 0, 0, 1]])


def rigid(a, b):
    ca, cb = a.mean(0), b.mean(0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    r = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    return r, cb - r @ ca


def material(name, colour, rough=.5, metal=0., coat=0.):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    s = m.node_tree.nodes["Principled BSDF"].inputs
    s["Base Color"].default_value, s["Roughness"].default_value, s["Metallic"].default_value = (*colour, 1), rough, metal
    s["Coat Weight"].default_value = coat
    return m


def mesh_object(name, points, polygons, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(to_blender(points).tolist(), [], [list(p) for p in polygons])
    me.polygons.foreach_set("use_smooth", np.full(len(me.polygons), smooth))
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def tube(points, radius, mat, name="tube", closed=False, smooth=False):
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.use_fill_caps = "3D", 1., 5, True
    points, radius = to_blender(np.asarray(points, float)), np.broadcast_to(radius, len(points))
    sp = c.splines.new("NURBS" if smooth else "POLY")
    sp.points.add(len(points) - 1)
    for p, xyz, r in zip(sp.points, points, radius):
        p.co, p.radius = (*xyz, 1), float(r)
    sp.use_cyclic_u, sp.use_smooth = closed, True
    if smooth:
        sp.use_endpoint_u, sp.order_u, c.resolution_u = True, 3, 8
    c.materials.append(mat)
    o = bpy.data.objects.new(name, c)
    bpy.context.scene.collection.objects.link(o)
    return o


def box(centre, size, mat, name="box", bevel=0.):
    x = np.array([[a, b, c] for a in (-.5, .5) for b in (-.5, .5) for c in (-.5, .5)]) * size + centre
    o = mesh_object(name, x, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mat, False)
    if bevel:
        q = o.modifiers.new("b", "BEVEL")
        q.width, q.segments = bevel, 3
    return o


def ring(centre, radius, n=72):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.stack([np.full(n, centre[0]), centre[1] + radius * np.cos(a), centre[2] + radius * np.sin(a)], 1)


def shell(groups, mat, voxel=.004, grow=0., soften=8, name="shell"):
    """Smooth closed shell around groups of points."""
    me, bm = bpy.data.meshes.new(name), bmesh.new()
    for points in groups:
        hull = bmesh.ops.convex_hull(bm, input=[bm.verts.new(p) for p in to_blender(points)])
        loose = [g for g in hull["geom_interior"] + hull["geom_unused"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.delete(bm, geom=list(set(loose)), context="VERTS")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    q = o.modifiers.new("remesh", "REMESH")
    q.mode, q.voxel_size, q.use_smooth_shade = "VOXEL", voxel, True
    q = o.modifiers.new("soften", "SMOOTH")
    q.iterations, q.factor = soften, .5
    if grow:
        q = o.modifiers.new("grow", "DISPLACE")
        q.strength, q.mid_level = grow, 0
    me.materials.append(mat)
    return o


class Athlete:
    """The body, dressed by painting regions of its skin and lifting the cloth a few millimetres."""

    def __init__(self, z, look, xray):
        self.faces, self.rest = z["faces"], z["rest"].astype(float)
        names = [str(n) for n in z["joint_names"]]
        self.j = {n: z["rest_joints"][names.index(n)].astype(float) for n in names}
        self.skin = look.get("skin", "light")
        self.outfit = {"sleeve": .72, **OUTFIT[look.get("outfit", "black")]}
        self.baggy = look.get("fit", "tight") == "loose"
        self.shoe_colour = look.get("shoes", "white")
        self.xray = xray
        self.style, self.hair = look.get("hair", "short"), HAIR[look.get("hair_colour", "brown")]
        self.regions()
        self.object = mesh_object("body", self.dress(z["vertices"][0].astype(float)), self.faces.tolist(), self.xray_material() if xray else self.material())
        for name, value in self.fields.items():
            self.object.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", value.astype(np.float32))
        self.object.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set("vector", self.rest.astype(np.float32).ravel())
        self.attached = []
        if not xray:
            self.trainers(z["toes"]) if "toes" in z else self.shoes()
            self.hairdo(look.get("helmet", True), z["vertices"][0].astype(float))
            if look.get("helmet", True):
                self.helmet(look)
            if look.get("glasses", False):
                self.glasses(look)

    def regions(self):
        p, j = self.rest, self.j
        along = lambda a, b: ((p - a) @ (b - a)) / ((b - a) @ (b - a))
        gap = lambda a, b: np.linalg.norm(p - (a + np.clip(along(a, b), 0, 1)[:, None] * (b - a)), axis=1)
        left = p[:, 0] > 0
        side = lambda f: np.where(left, f("l"), f("r"))
        thigh = side(lambda s: along(j[f"{s}_upleg"], j[f"{s}_lowleg"]))
        shin = side(lambda s: along(j[f"{s}_lowleg"], j[f"{s}_talocrural"]))
        upper = side(lambda s: along(j[f"{s}_uparm"], j[f"{s}_lowarm"]))
        to_arm = np.min([np.minimum(gap(j[f"{s}_uparm"], j[f"{s}_lowarm"]), gap(j[f"{s}_lowarm"], j[f"{s}_wrist"] * 1.8 - j[f"{s}_lowarm"] * .8)) for s in "lr"], 0)
        to_leg = np.min([np.minimum(gap(j[f"{s}_upleg"], j[f"{s}_lowleg"]), gap(j[f"{s}_lowleg"], j[f"{s}_talocrural"])) for s in "lr"], 0)
        hips, chest = (j["l_upleg"] + j["r_upleg"]) / 2, (j["l_uparm"] + j["r_uparm"]) / 2
        arm = (np.abs(p[:, 0]) > abs(j["l_uparm"][0])) & (to_arm < to_leg) & (to_arm < gap(hips, chest)) & (to_arm < np.where(side(lambda s: along(j[f"{s}_lowarm"], j[f"{s}_wrist"])) > 0, .15, .085))
        ankle, neck, eye = side(lambda s: j[f"{s}_talocrural"][1]), j["c_neck"][1], (j["l_eye"] + j["r_eye"]) / 2
        head = p[:, 1] > neck + .06
        depth = p[head][:, 2]
        self.arm, self.head, self.eye = arm, head & ~arm, eye
        front = (p[:, 2] - depth.min()) / (depth.max() - depth.min())
        shorts = np.where(arm, -1., np.clip(np.minimum((.46 if self.baggy else .72) - thigh, (hips[1] + .10 - p[:, 1]) * 4), -1, 1))
        # the forearm hangs below the hips and must not be taken for shorts, nor the sleeve for the trunk
        lower = side(lambda s: along(j[f"{s}_lowarm"], j[f"{s}_wrist"]))
        sleeve = self.outfit["sleeve"] if not self.baggy or self.outfit["sleeve"] > 1 else .42
        cuff = np.where(lower > .05, -1., sleeve - upper) if sleeve <= 1 else np.where(lower < .2, .5, .93 - lower)
        jersey = np.where(arm, cuff, np.minimum((p[:, 1] - hips[1] - .03) * 4, (neck + (-.045 if self.baggy else .035) - p[:, 1]) * 8))
        hair = np.clip((p[:, 1] - eye[1] - np.interp(front, [0, .3, .5, .72, .9, 1], [-.055, -.03, .02, .05, .068, .075])) * 10, -1, 1)
        self.fields = {
            "shorts": shorts, "jersey": jersey, "sock": np.where(arm, -1., shin - .70), "shoe": np.where(arm, -1., (ankle - p[:, 1]) * 10),
            "hair": np.where(arm | ~head, -1., hair), "trunk": np.where(arm, 0., 1.),
        }
        if self.style == "bald":
            self.fields["hair"][:] = -1.
        f = self.fields
        lift = np.zeros(len(p))
        lift[f["shorts"] > 0] = .003
        lift[f["jersey"] > 0] = .006
        lift[f["shoe"] > 0] = -.003
        lift[(f["sock"] > 0) & (f["shoe"] <= 0)] = .002
        top = f["hair"] > 0
        lift[top] = {"shaved": .0005, "short": .003}.get(self.style, .004) * np.clip(f["hair"][top] / .45, 0, 1)
        e = np.concatenate([self.faces[:, [0, 1]], self.faces[:, [1, 2]], self.faces[:, [2, 0]]])
        self.a, self.b = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]
        self.count = np.maximum(np.bincount(self.a, minlength=len(p)), 1)[:, None]
        f["trunk"] = self.relax(f["trunk"][:, None], None, 6)[:, 0]
        if self.baggy:                                         # under loose clothes the body keeps its shape
            covered = np.maximum(f["shorts"], f["jersey"])     # and a little less of it, so that no skin shows through
            lift[covered > 0] = -.009 * np.clip(covered[covered > 0] / .06, 0, 1) * (not self.xray)
        self.lift, self.loose = self.relax(lift[:, None], None, 2)[:, 0], (f["jersey"] > .05) & (not self.baggy)

    def relax(self, x, where, times):
        for _ in range(times):
            mean = np.stack([np.bincount(self.a, x[self.b, i], minlength=len(x)) for i in range(x.shape[1])], 1) / self.count
            x = x + .5 * (mean - x) * (1. if where is None else where[:, None])
        return x

    def dress(self, x):
        y = self.relax(x, self.loose, 6)
        f = np.cross(x[self.faces[:, 1]] - x[self.faces[:, 0]], x[self.faces[:, 2]] - x[self.faces[:, 0]])
        n = np.stack([sum(np.bincount(self.faces[:, i], f[:, k], minlength=len(x)) for i in range(3)) for k in range(3)], 1)
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        return x + n * ((y - x) * n).sum(1, keepdims=True) + n * self.lift[:, None]

    def material(self):
        m = material("skin and clothes", (.5, .5, .5), .55)
        t, out = m.node_tree, m.node_tree.nodes["Principled BSDF"]
        link = t.links.new

        def node(kind, **values):
            n = t.nodes.new(kind)
            for k, v in values.items():
                setattr(n, k, v)
            return n
        rest = node("ShaderNodeAttribute", attribute_name="rest")

        def noise(scale, detail=4.):
            n = node("ShaderNodeTexNoise")
            n.inputs["Scale"].default_value, n.inputs["Detail"].default_value = scale, detail
            link(rest.outputs["Vector"], n.inputs["Vector"])
            return n.outputs["Fac"]

        def ramp(source, a, b):
            n = node("ShaderNodeMapRange")
            n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = a, b
            link(source, n.inputs["Value"])
            return n.outputs["Result"]

        def mix(factor, a, b):
            n = node("ShaderNodeMix", data_type="RGBA")
            link(factor, n.inputs["Factor"])
            for i, v in ((6, a), (7, b)):
                if isinstance(v, tuple):
                    n.inputs[i].default_value = (*v, 1)
                else:
                    link(v, n.inputs[i])
            return n.outputs[2]
        field = lambda name: node("ShaderNodeAttribute", attribute_name=name).outputs["Fac"]
        inside = lambda name: ramp(field(name), 0., .004)
        tone = lambda c, *f: tuple(min(1., x * k) for x, k in zip(c, f))
        skin, hair, o = SKIN[self.skin], self.hair, self.outfit
        colour = mix(ramp(noise(14, 6), .3, .7), tone(skin, .88, .83, .80), tone(skin, 1.08, 1.08, 1.08))
        colour = mix(ramp(noise(260, 2), .68, .76), colour, tone(skin, .62, .50, .45))
        colour = mix(ramp(field("hair"), 0., .12), colour, mix(ramp(noise(330), .35, .7), tone(hair, .6, .6, .6), tone(hair, 1.8, 1.8, 1.8)))
        colour = mix(inside("sock"), colour, (.78, .78, .80))
        colour = mix(inside("shoe"), colour, (.70, .70, .72))
        colour = mix(inside("shorts"), colour, o["shorts"])
        xyz = node("ShaderNodeSeparateXYZ")
        link(rest.outputs["Vector"], xyz.inputs[0])
        band = node("ShaderNodeMath", operation="COMPARE")
        band.inputs[1].default_value, band.inputs[2].default_value = float((self.j["l_upleg"][1] + self.j["l_uparm"][1]) / 2 + .1), .045
        link(xyz.outputs["Y"], band.inputs[0])
        chest = node("ShaderNodeMath", operation="MULTIPLY")
        link(band.outputs[0], chest.inputs[0])
        link(ramp(field("trunk"), .48, .52), chest.inputs[1])
        colour = mix(inside("jersey"), colour, mix(chest.outputs[0], o["jersey"], o["band"]))
        link(colour, out.inputs["Base Color"])
        cloth = node("ShaderNodeMath", operation="MAXIMUM")
        link(inside("jersey"), cloth.inputs[0])
        link(inside("shorts"), cloth.inputs[1])
        rough = node("ShaderNodeMix")
        rough.inputs[2].default_value, rough.inputs[3].default_value = .46, .80
        link(cloth.outputs[0], rough.inputs[0])
        link(rough.outputs[0], out.inputs["Roughness"])
        fold, height = node("ShaderNodeBump"), node("ShaderNodeMath", operation="MULTIPLY")
        fold.inputs["Strength"].default_value, fold.inputs["Distance"].default_value = .25, .012
        link(noise(9, 3), height.inputs[0])
        link(inside("jersey"), height.inputs[1])
        link(height.outputs[0], fold.inputs["Height"])
        link(fold.outputs["Normal"], out.inputs["Normal"])
        return m

    def xray_material(self):
        """Clear in the middle, visible on the outline, so that the bones can be read."""
        m = bpy.data.materials.new("glass body")
        m.use_nodes = True
        t = m.node_tree
        clear, solid, mix, edge = (t.nodes.new(f"ShaderNode{k}") for k in ("BsdfTransparent", "BsdfDiffuse", "MixShader", "LayerWeight"))
        curve = t.nodes.new("ShaderNodeMapRange")
        curve.inputs["To Min"].default_value, curve.inputs["To Max"].default_value = .07, .75
        edge.inputs["Blend"].default_value = .32
        solid.inputs["Color"].default_value = (.22, .48, .80, 1)
        t.links.new(edge.outputs["Facing"], curve.inputs["Value"])
        t.links.new(curve.outputs["Result"], mix.inputs[0])
        t.links.new(clear.outputs[0], mix.inputs[1])
        t.links.new(solid.outputs[0], mix.inputs[2])
        t.links.new(mix.outputs[0], t.nodes["Material Output"].inputs["Surface"])
        return m

    def shoes(self):
        p = self.rest
        upper, sole, dial = material("shoe", (.72, .72, .74), .35, coat=.3), material("sole", (.03, .03, .03), .35, coat=.4), material("dial", (.03, .03, .03), .3, .5)
        for s, side in (("l", p[:, 0] > 0), ("r", p[:, 0] < 0)):
            ankle = self.j[f"{s}_talocrural"]
            who = np.where(side & ~self.arm & (p[:, 1] < ankle[1] + .004))[0]
            q = p[who]
            z, floor = ankle[2], q[:, 1].min()
            under = q[q[:, 1] < floor + .03]
            c = under.mean(0)
            under = np.stack([c[0] + (under[:, 0] - c[0]) * 1.05, np.full(len(under), floor), c[2] + (under[:, 2] - c[2]) * 1.025], 1)
            parts = [shell([q[q[:, 2] > z + .035], q[q[:, 2] < z + .055], q[(q[:, 2] > z - .01) & (q[:, 2] < z + .11)]], upper, .0035, .003, 10, "shoe"),
                     shell([np.concatenate([under + [0, .004, 0], under - [0, .009, 0]])], sole, .003, 0., 3, "sole")]
            for d in (.055, .095):
                near = q[np.abs(q[:, 2] - z - d) < .012]
                top = near[near[:, 1] > np.percentile(near[:, 1], 85)].mean(0)
                out = near[:, 0].max() if s == "l" else near[:, 0].min()
                parts.append(tube([[(top[0] + out) / 2, top[1] - .004, z + d], [(top[0] + out) / 2 + (.004 if s == "l" else -.004), top[1] + .008, z + d]], .009, dial))
            self.attached.append((who[q[:, 1] < ankle[1] - .02], parts))

    def hairdo(self, helmet, first):
        """Thousands of strands that grow from the scalp and follow the head. Loose hair falls towards the ground."""
        if self.style == "bald":
            return
        p, eye, rng = self.rest, self.eye, np.random.default_rng(3)
        who = np.where(self.head & (p[:, 1] > eye[1] + .02))[0]
        q = p[self.head]
        back, half = q[:, 2].min(), np.abs(q[:, 0]).max()
        middle = np.array([0, eye[1], (back + q[:, 2].max()) / 2])
        down = rigid(p[who], first[who])[0].T @ [0., -1., 0.]  # towards the ground, for a head held as in the first picture
        press = .3 if helmet else 1.                          # hair is flat under a helmet
        m = material("hair", self.hair, .5)
        t = m.node_tree
        strand, shade = t.nodes.new("ShaderNodeHairInfo"), t.nodes.new("ShaderNodeMix")
        shade.data_type = "RGBA"
        shade.inputs[6].default_value, shade.inputs[7].default_value = (*[c * .45 for c in self.hair], 1), (*[min(1, c * 1.5) for c in self.hair], 1)
        t.links.new(strand.outputs["Random"], shade.inputs["Factor"])
        t.links.new(shade.outputs[2], t.nodes["Principled BSDF"].inputs["Base Color"])

        def strands(lines, thickness, name="hair"):
            """lines: strands x points x 3."""
            n, k = lines.shape[:2]
            c = bpy.data.hair_curves.new(name)
            c.add_curves([k] * n)
            c.attributes["position"].data.foreach_set("vector", to_blender(lines.reshape(-1, 3)).astype(np.float32).ravel())
            radius = np.tile(thickness * np.interp(np.linspace(0, 1, k), [0, .6, 1], [1, .9, .25]), n) * np.repeat(rng.uniform(.7, 1.25, n), k)
            c.attributes.new("radius", "FLOAT", "POINT").data.foreach_set("value", radius.astype(np.float32))
            c.materials.append(m)
            o = bpy.data.objects.new(name, c)
            bpy.context.scene.collection.objects.link(o)
            return o

        # the scalp: where hair grows, and how far the skin is from the middle of the head in any direction
        f = self.faces[(self.fields["hair"][self.faces] > .06).all(1) & self.head[self.faces].all(1)]
        corner = p[f]
        area = np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1)
        skull = q[q[:, 1] > eye[1] - .06] - middle
        distance = np.linalg.norm(skull, axis=1)
        skull = skull / distance[:, None]

        def grow(n):
            u = rng.dirichlet([1, 1, 1], n)
            return (corner[rng.choice(len(f), n, p=area / area.sum())] * u[:, :, None]).sum(1)

        def on_scalp(d, above):
            """Points in the directions d, a little above the skin."""
            out = np.empty(len(d))
            for a in range(0, len(d), 4000):
                near = d[a:a + 4000] @ skull.T
                best = np.argpartition(-near, 6, axis=1)[:, :6]
                w = 1 / (1.0005 - np.take_along_axis(near, best, 1))
                out[a:a + 4000] = (distance[best] * w).sum(1) / w.sum(1)
            return middle + d * (out + above)[:, None]

        def comb(roots, target, points, above, reach=1.):
            """Strands that lie on the head from their root towards a direction."""
            d = roots - middle
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            angle = np.arccos(np.clip((d * target).sum(1), -.98, 1))
            lines = np.empty((len(d), points, 3))
            for i, s in enumerate(np.linspace(0, reach, points)):
                w = (np.sin((1 - s) * angle)[:, None] * d + np.sin(s * angle)[:, None] * target) / np.maximum(np.sin(angle), 1e-3)[:, None]
                lines[:, i] = on_scalp(w / np.linalg.norm(w, axis=1, keepdims=True), above * min(1., .25 + 3 * s))
            return lines
        if self.style in ("shaved", "short", "curly"):
            n = {"shaved": 14000, "short": 12000, "curly": 5000}[self.style]
            roots = grow(n)
            up = roots - middle
            height = np.clip(up[:, 1] / .10, 0, 1)            # 0 above the ears, 1 on the top
            up /= np.linalg.norm(up, axis=1, keepdims=True)
            if self.style == "curly":
                a, turns = rng.uniform(0, 2 * np.pi, n), rng.uniform(2.2, 3.4, n)
                side = np.cross(up, rng.normal(size=(n, 3)))
                side /= np.linalg.norm(side, axis=1, keepdims=True)
                other = np.cross(up, side)
                length = (.014 + .020 * height) * rng.uniform(.75, 1.1, n) * press
                s = np.linspace(0, 1, 18)
                turn = a[:, None] + 2 * np.pi * turns[:, None] * s
                lines = roots[:, None] + up[:, None] * (length[:, None] * s)[..., None] + .0048 * np.minimum(1, 4 * s)[None, :, None] * (side[:, None] * np.cos(turn)[..., None] + other[:, None] * np.sin(turn)[..., None])
                self.attached.append((who, [strands(lines, .0008)]))
                return
            lock = grow(170)                                  # neighbours lean the same way, as locks do
            near = np.argmin(((roots[:, None] - lock[None]) ** 2).sum(2), 1)
            lean = rng.normal(0, .45, (170, 3))[near] + rng.normal(0, .12, (n, 3))
            flow = np.stack([np.sign(roots[:, 0]) * .1, -1.1 * (1 - height), np.where(height > .55, .8, -.35)], 1) + lean
            flow -= up * (flow * up).sum(1, keepdims=True)
            flow /= np.linalg.norm(flow, axis=1, keepdims=True)
            length = (.004 if self.style == "shaved" else .011 + .026 * height ** 1.5) * rng.uniform(.7, 1.15, n)
            rise = .8 if self.style == "shaved" else (.25 + .55 * height) * press
            s = np.linspace(0, 1, 5)
            lines = roots[:, None] + flow[:, None] * (length[:, None] * s ** 1.3)[..., None] + up[:, None] * ((length * rise)[:, None] * np.sin(s * 1.9) + .001)[..., None]
            self.attached.append((who, [strands(lines, .00035 if self.style == "shaved" else .00075)]))
            return
        above = rng.uniform(.002, .009, 9000) * (.5 if helmet else 1.)
        roots = grow(9000)
        if self.style in ("bun", "ponytail"):                 # pulled back to the tie
            knot = np.array([0, eye[1] + (.012 if self.style == "bun" else -.005), back - .004])
            target = (knot - middle) / np.linalg.norm(knot - middle) + rng.normal(0, .05, (9000, 3))
            target /= np.linalg.norm(target, axis=1, keepdims=True)
            self.attached.append((who, [strands(comb(roots, target, 9, above * .7), .0008)]))
            tie = tube(ring([0, 0, 0], .016, 30)[:, [1, 2, 0]] + knot - [0, 0, .004], .0035, material("tie", (.02, .02, .025), .7), closed=True)
            if self.style == "bun":                           # a coil of hair
                n, s = 1500, np.linspace(0, 1, 16)
                a, tilt = rng.uniform(0, 2 * np.pi, n)[:, None] + s * 3.6, rng.uniform(-1, 1, n)[:, None] + rng.normal(0, .1, (n, 16)).cumsum(1) * .3
                r = .034 * np.cos(tilt * .9) + rng.normal(0, .0012, (n, 1))
                coil = knot + [0, .002, -.024] + np.stack([r * np.cos(a), r * np.sin(a), .027 * np.sin(tilt * .95)], 2)
                self.attached.append((who, [strands(coil, .0010), shell([knot + [0, .002, -.024] + rng.normal(size=(200, 3)) / 60], m, .004, 0., 2, "core"), tie]))
                return
            n, s = 1400, np.linspace(0, 1, 9)
            tips = down * rng.uniform(.16, .25, n)[:, None] + rng.normal(0, .017, (n, 3)) - [0, 0, .012]
            first = rng.normal(0, .007, (n, 3))
            lines = first[:, None] + (tips - first)[:, None] * s[None, :, None] + np.array([0, .045, -.045]) * np.sin(np.pi * s ** .8)[None, :, None] + rng.normal(0, .0012, (n, 9, 3)).cumsum(1)
            self.attached.append((who, [tie, strands(lines + knot - [0, 0, .004], .0009)]))
            return
        # bob and long: a parting on the left of the middle, hair falls over the sides and the back
        side = np.where(roots[:, 0] > .014, 1., -1.)
        a = np.clip(np.abs(np.arctan2(roots[:, 0] - .014, roots[:, 2] - middle[2])), np.radians(84), np.radians(178)) + rng.normal(0, .06, 9000)
        a = np.maximum(a, np.radians(80))
        level = rng.uniform(-.25, -.05, 9000)
        target = np.stack([side * np.sin(a) * np.cos(level), np.sin(level), np.cos(a) * np.cos(level)], 1)
        lines = comb(roots, target, 9, above + .004 * press)
        end = lines[:, -1]
        if self.style == "bob":                               # straight down to the jaw, the tips turn in
            fall = (end[:, 1] - (eye[1] - rng.uniform(.088, .104, 9000)))[:, None]
            s = np.linspace(.25, 1, 5)
            more = end[:, None] + np.stack([-(end[:, 0] - 0)[:, None] * .16 * s ** 3, -fall * s, -(end[:, 2] - middle[2])[:, None] * .12 * s ** 3], 2)
            self.attached.append((who, [strands(np.concatenate([lines, more], 1), .0008)]))
            return
        s = np.linspace(.12, 1, 8)[None, :, None]             # long: over the shoulders, towards the ground
        out = (end - middle) * [1, 0, 1]
        fall = down * rng.uniform(.17, .25, 9000)[:, None] + rng.normal(0, .006, (9000, 3))
        more = end[:, None] + fall[:, None] * s + out[:, None] * .10 * np.sin(np.pi * s) + rng.normal(0, .0007, (9000, 8, 3)).cumsum(1)
        self.attached.append((who, [strands(np.concatenate([lines, more], 1), .0008)]))

    def helmet(self, look):
        p, eye = self.rest, self.eye
        who = np.where(self.head & (p[:, 1] > eye[1] + .02))[0]
        q = p[who]
        c = np.array([0, eye[1] + .02, (q[:, 2].min() + q[:, 2].max()) / 2])
        front = (q[:, 2] - q[:, 2].min()) / np.ptp(q[:, 2])
        keep = q[q[:, 1] > eye[1] + np.interp(front, [0, .35, 1], [.015, .035, .055])]
        out = keep - c
        out = c + out + out / np.linalg.norm(out, axis=1, keepdims=True) * [.020, .030, .026]
        colour = PAINT.get(look.get("helmet_colour", "white"), PAINT["white"])
        m = material("helmet", colour, .3, coat=.6)
        t = m.node_tree                                       # dark air vents running from front to back
        coordinates, xyz, wave, combine, mask = (t.nodes.new(f"ShaderNode{k}") for k in ("TexCoord", "SeparateXYZ", "Math", "Math", "Mix"))
        t.links.new(coordinates.outputs["Object"], xyz.inputs[0])
        wave.operation = "PINGPONG"
        wave.inputs[1].default_value = .019
        t.links.new(xyz.outputs["X"], wave.inputs[0])
        combine.operation = "GREATER_THAN"
        combine.inputs[1].default_value = .0135
        t.links.new(wave.outputs[0], combine.inputs[0])
        mask.data_type = "RGBA"
        mask.inputs[6].default_value, mask.inputs[7].default_value = (*colour, 1), (.02, .02, .022, 1)
        t.links.new(combine.outputs[0], mask.inputs["Factor"])
        t.links.new(mask.outputs[2], t.nodes["Principled BSDF"].inputs["Base Color"])
        strap = material("strap", (.02, .02, .02), .8)
        chin = np.array([0, eye[1] - .115, eye[2] - .035])
        parts = [shell([out], m, .004, 0., 6, "helmet")]
        half = np.abs(q[:, 0]).max() + .004
        for s in (-1, 1):
            parts.append(tube([[s * half, eye[1] + .04, c[2] + .02], [s * (half - .004), eye[1] - .04, c[2] + .015], [s * .035, chin[1] + .012, chin[2] - .02], chin], .0035, strap, smooth=True))
        self.attached.append((who, parts))

    def glasses(self, look):
        """Sports glasses: one wide curved lens, a frame along its top, arms that go over the ears."""
        p, eye = self.rest, self.eye
        near = self.head & (np.abs(p[:, 1] - eye[1]) < .006)
        k = np.abs(p[near][:, 0]).max() / .083                 # width of this head
        a = np.radians(np.linspace(-78, 78, 53))
        x, z = .073 * np.sin(a), -.020 + .055 * np.cos(a)
        side = np.abs(a / a.max()) ** 3
        top, low = .021 - .006 * side, -.024 + .017 * side + .019 * np.exp(-(x / .013) ** 2)          # room for the nose
        rows = [np.stack([x, top + (low - top) * t, z - .007 * t ** 1.5], 1) * k + eye for t in np.linspace(0, 1, 9)]
        n = len(a)
        quads = [(r * n + i, r * n + i + 1, r * n + n + i + 1, r * n + n + i) for r in range(len(rows) - 1) for i in range(n - 1)]
        lens = mesh_object("lens", np.concatenate(rows), quads, material("lens", LENS[look.get("lens", "smoke")], .07, .75, coat=1.))
        q = lens.modifiers.new("thick", "SOLIDIFY")
        q.thickness = .0014
        dark = material("frame", (.02, .02, .022), .35, coat=.3)
        parts = [lens, tube(rows[0], .0021, dark)]
        for s in (-1, 1):
            hinge = rows[0][-1 if s > 0 else 0]
            arm = np.array([[.0785 * s, .013, -.045], [.0835 * s, .012, -.078], [.0830 * s, -.004, -.098]]) * k + eye
            parts.append(tube([hinge, hinge + [s * .001, 0, -.004], *arm], [.0032, .0030, .0024, .0020, .0018], dark, smooth=True))
        self.attached.append((np.where(self.head & (p[:, 1] > eye[1] - .03))[0], parts))

    def trainers(self, _):
        """Running shoes: a thick sole that curves up at both ends, a knitted upper, laces."""
        p, self.bending = self.rest, []
        main, second = SHOES[self.shoe_colour]
        upper, sole, trim = material("shoe", main, .75), material("sole", (.78, .78, .76), .6), material("trim", second, .5)
        rubber = material("rubber", (.04, .04, .045), .8)
        for s, side in (("l", p[:, 0] > 0), ("r", p[:, 0] < 0)):
            ankle, ball = self.j[f"{s}_talocrural"], self.j[f"{s}_ball"]
            who = np.where(side & ~self.arm & (p[:, 1] < ankle[1] + .012))[0]
            q = p[who]
            floor, z = q[:, 1].min(), ankle[2]
            under = q[q[:, 1] < floor + .035]
            c, (z0, z1) = under.mean(0), (q[:, 2].min(), q[:, 2].max())
            def outline(wide, long, y):
                u = np.stack([c[0] + (under[:, 0] - c[0]) * wide, np.full(len(under), y), c[2] + (under[:, 2] - c[2]) * long], 1)
                t = np.clip((u[:, 2] - (z1 - .075)) / .085, 0, 1), np.clip((z0 + .035 - u[:, 2]) / .05, 0, 1)
                return u + np.stack([0 * t[0], .016 * t[0] ** 2 + .008 * t[1] ** 2, 0 * t[0]], 1)
            slices = lambda u, n=6: [u[(u[:, 2] >= a - .012) & (u[:, 2] <= b + .012)] for a, b in zip(np.linspace(u[:, 2].min(), u[:, 2].max(), n + 1)[:-1], np.linspace(u[:, 2].min(), u[:, 2].max(), n + 1)[1:])]
            foam = np.concatenate([outline(1.10, 1.035, floor + .010), outline(1.13, 1.045, floor - .006), outline(1.10, 1.03, floor - .021)])
            tread = np.concatenate([outline(1.09, 1.02, floor - .020), outline(1.07, 1.01, floor - .025)])
            parts = [shell([g for g in (q[q[:, 2] > z + .035], q[q[:, 2] < z + .055], q[(q[:, 2] > z - .01) & (q[:, 2] < z + .11)]) if len(g) > 3], upper, .0035, .004, 10, "shoe"),
                     shell(slices(foam), sole, .0035, 0., 5, "sole"), shell(slices(tread), rubber, .003, 0., 2, "tread")]
            bpy.context.view_layer.update()
            view = bpy.context.evaluated_depsgraph_get()
            knit = parts[0].evaluated_get(view).data            # the finished upper: laces and stripes lie on it
            skin = np.empty(len(knit.vertices) * 3, np.float32)
            knit.vertices.foreach_get("co", skin)
            skin = skin.reshape(-1, 3).astype(float) @ B
            for k, d in enumerate(np.linspace(.058, .112, 6)):  # laces
                near = skin[np.abs(skin[:, 2] - z - d) < .004]
                near = near[near[:, 1] > near[:, 1].max() - .022]
                x0 = near[near[:, 1].argmax(), 0]
                line = []
                for dx in np.linspace(-.021, .021, 7):
                    here = near[np.abs(near[:, 0] - x0 - dx) < .006]
                    if len(here):
                        line.append([x0 + dx, here[:, 1].max() + .0008, z + d + dx * (.20 if k % 2 else -.20)])
                if len(line) > 2:
                    parts.append(tube(line, .0023, sole))
            for outer in (1, -1):                               # two slanted stripes on each side
                for shift in (0., .022):
                    line = []
                    for t in np.linspace(0, 1, 6):
                        y, zz = floor + .010 + .042 * t, z + .072 - shift - .030 * t
                        near = skin[(np.abs(skin[:, 1] - y) < .005) & (np.abs(skin[:, 2] - zz) < .005) & ((skin[:, 0] - c[0]) * outer > 0)]
                        if len(near):
                            line.append([near[:, 0].max() if outer > 0 else near[:, 0].min(), y, zz])
                    if len(line) > 2:
                        parts.append(tube(line, .0034, trim))
            bpy.context.view_layer.update()
            solid = []
            view = bpy.context.evaluated_depsgraph_get()
            for o in parts:
                me = bpy.data.meshes.new_from_object(o.evaluated_get(view), depsgraph=view)
                new = bpy.data.objects.new(o.name, me)
                bpy.context.scene.collection.objects.link(new)
                bpy.data.objects.remove(o)
                me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
                xyz = np.empty(len(me.vertices) * 3, np.float32)
                me.vertices.foreach_get("co", xyz)
                points = xyz.reshape(-1, 3).astype(float) @ B
                w = np.clip((points[:, 2] - ball[2] + .012) / .040, 0, 1)[:, None]
                solid.append((new, points, w * w * (3 - 2 * w)))
            low = q[:, 1] < ankle[1] - .02
            self.bending.append({"back": who[low & (q[:, 2] < ball[2] - .015)], "front": who[low & (q[:, 2] > ball[2] + .015)], "parts": solid})

    def frame(self, x):
        me = self.object.data
        me.vertices.foreach_set("co", to_blender(self.dress(x)).astype(np.float32).ravel())
        me.update()
        for soft in getattr(self, "bending", []):              # running shoes bend under the toes
            (r0, p0), (r1, p1) = (rigid(self.rest[w], x[w]) for w in (soft["back"], soft["front"]))
            for o, points, w in soft["parts"]:
                o.data.vertices.foreach_set("co", to_blender((points @ np.asarray(r0).T + p0) * (1 - w) + (points @ np.asarray(r1).T + p1) * w).astype(np.float32).ravel())
                o.data.update()
        for who, parts in self.attached:
            m = pose(*rigid(self.rest[who], x[who]))
            for o in parts:
                o.matrix_world = m


class Clothes:
    """T-shirt and shorts, whose folds were worked out before the pictures."""

    def __init__(self, z, look):
        outfit, self.items = OUTFIT[look.get("outfit", "black")], []
        for name, colour, weave in (("shorts", outfit["shorts"], 900.), ("shirt", outfit["jersey"], 700.)):
            if f"{name}_points" not in z:
                continue
            m = material(name, colour, .88)
            t = m.node_tree
            surface = t.nodes["Principled BSDF"]
            surface.inputs["Sheen Weight"].default_value = .25
            noise, bump = t.nodes.new("ShaderNodeTexNoise"), t.nodes.new("ShaderNodeBump")
            noise.inputs["Scale"].default_value = weave
            bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .18, .0006
            t.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            t.links.new(bump.outputs["Normal"], surface.inputs["Normal"])
            o = mesh_object(name, z[f"{name}_points"][0], z[f"{name}_faces"], m)
            for kind, values in (("SUBSURF", {"levels": 1, "render_levels": 1}), ("SOLIDIFY", {"thickness": .0016, "offset": 0.})):
                q = o.modifiers.new(kind.lower(), kind)
                for k, v in values.items():
                    setattr(q, k, v)
            self.items.append((f"{name}_points", o))

    def frame(self, z, at):
        for key, o in self.items:
            o.data.vertices.foreach_set("co", to_blender(between(z[key], [at])[0]).astype(np.float32).ravel())
            o.data.update()


class Held:
    """A stick in the hands, or a barbell on the back. It goes through two points."""

    def __init__(self, z, settings):
        dark, steel = material("stick", (.45, .30, .16), .5), material("steel", (.50, .51, .53), .3, 1.)
        across = lambda x, r, mat, name: tube([[x[0], 0, 0], [x[1], 0, 0]], r, mat, name)
        if settings["kind"] == "overhead":
            half = float(np.abs(np.diff(z["held"][..., 0], axis=1)).max()) / 2 + .16
            self.parts = [across((-half, half), .0125, dark, "stick")]
        else:
            self.parts = [across((-1.1, 1.1), .014, steel, "bar"), *(across((s * .66, s * 1.1), .025, steel, "sleeve") for s in (-1, 1))]
            rubber, x, left = material("plate", (.02, .02, .022), .6), .672, (float(settings["load"]) - 20) / 2
            for kilos, radius, thick in ((20, .225, .046), (10, .195, .034), (5, .150, .028), (2.5, .110, .022)):
                while left >= kilos - 1e-6:
                    left -= kilos
                    for s in (-1, 1):
                        self.parts += [across((s * x, s * (x + thick)), radius, rubber, "plate"), across((s * (x - .001), s * (x + thick + .001)), .045, steel, "hub")]
                    x += thick + .003

    def frame(self, ends):
        """ends: the point on the left and the one on the right."""
        along = ends[0] - ends[1]
        along = along / np.linalg.norm(along) if np.linalg.norm(along) > 1e-6 else np.array([1., 0, 0])
        up = np.array([0, 1., 0]) - along * along[1]
        up /= np.linalg.norm(up)
        for o in self.parts:
            o.matrix_world = pose(np.stack([along, up, np.cross(along, up)], 1), ends.mean(0))


class Bones:
    """The bones of the OpenSim model, moved by the inverse kinematics."""

    def __init__(self, folder):
        z = np.load(folder / "bones.npz")
        ivory = material("bone", (.86, .78, .62), .45)
        s = ivory.node_tree.nodes["Principled BSDF"].inputs
        s["Emission Color"].default_value, s["Emission Strength"].default_value = (.86, .78, .62, 1), .22
        self.transforms, self.items = z["transforms"], []
        for i, body in enumerate(z["body"]):
            points, ends, flat = z[f"points_{i}"], z[f"ends_{i}"], z[f"flat_{i}"]
            self.items.append((int(body), mesh_object("bone", points, np.split(flat, ends[:-1]), ivory)))

    def frame(self, i):
        for body, o in self.items:
            m = self.transforms[i, body]
            o.matrix_world = pose(m[:, :3], m[:, 3])


class Bike:
    """A road bike drawn around the rider: the saddle is under them and the bar is in their hands."""
    RADIUS, REAR, FRONT = .336, np.array([0, .336, -.410]), np.array([0, .336, .585])

    def __init__(self, z, clip, trainer):
        b, before = clip["settings"]["bike"], set(bpy.data.objects)
        self.aero = b.get("position") == "aero"
        self.crank, self.bb = b["crank_length"], np.array([0, clip["bottom_bracket"], 0.])
        self.pedal_width, self.trainer = b["pedal_width"], trainer
        paint = material("paint", PAINT.get(clip["look"].get("bike_colour", "black"), PAINT["black"]), .28, coat=.8)
        carbon, metal, rubber = material("carbon", (.016, .016, .018), .38, coat=.3), material("metal", (.55, .56, .58), .28, 1.), material("rubber", (.012, .012, .012), .75)
        self.carbon, self.metal, self.rubber = carbon, metal, rubber
        self.fork_y = .70
        # saddle: under the lowest part of the pelvis that touches it
        rest, joints = z["rest"].astype(float), dict(zip([str(n) for n in z["joint_names"]], z["rest_joints"].astype(float)))
        hip = (joints["l_upleg"] + joints["r_upleg"]) / 2
        seat = (np.abs(rest[:, 0]) < .075) & (np.abs(rest[:, 0]) > .02) & (rest[:, 1] > hip[1] - .14) & (rest[:, 1] < hip[1] + .02) & (rest[:, 2] < hip[2])
        height = (float(z["saddle_top"][0]) if clip["settings"]["motion"].get("standing") else float(np.median(z["vertices"][:, seat, 1].min(1)))) + .010
        back = float(z["saddle"][2])
        nose, tail = back + .165, back - .105
        length = np.linspace(0, 1, 15)
        width = np.interp(length, [0, .12, .3, .55, .85, 1], [.052, .070, .064, .030, .020, .012])
        rows = []
        for u, w in zip(length, width):
            zz, dip = tail + u * (nose - tail), -.012 * np.sin(np.pi * u) + (.006 if u < .1 else 0)
            rows += [[x * w, height + dip - .012 * abs(x) ** 2.5 - (0 if top else .024), zz] for top in (1, 0) for x in (-1, 0, 1)]
        shell([np.array(rows[i * 6:(i + 2) * 6]) for i in range(len(length) - 1)], material("saddle", (.02, .02, .022), .5), .005, 0., 6, "saddle")
        lean = np.array([0, math.sin(math.radians(73.5)), -math.cos(math.radians(73.5))])
        clamp = np.array([0, height - .062, back + .015])
        top_y = min(self.bb[1] + .50, clamp[1] - .09)
        seat_top = self.bb + lean * (top_y - self.bb[1]) / lean[1]
        tube([seat_top - lean * .03, [0, clamp[1] - .03, seat_top[2] + (clamp[1] - .03 - top_y) * lean[2] / lean[1]], clamp], .0137, carbon, smooth=True)
        for s in (-1, 1):
            tube([[s * .021, clamp[1] + .024, clamp[2] - .085], [s * .021, clamp[1] + .004, clamp[2] - .045], [s * .021, clamp[1] + .004, clamp[2] + .04], [s * .012, clamp[1] + .03, clamp[2] + .12]], .0035, metal, smooth=True)
        # the frame is built to size: a normal stem reaches the bar, so the front end goes where the hands need it
        hands, knuckles = z["hands"].astype(float), z["knuckles"].astype(float)
        along = (knuckles - hands).mean(0) * [0, 1, 1]
        along /= np.linalg.norm(along)
        hood = {s: knuckles[i] + along * .005 + [-.022 * s, -.012, 0] for i, s in enumerate((1, -1))}
        half = float(np.mean([abs(h[0]) for h in hood.values()]))
        mean = np.mean(list(hood.values()), 0)
        bar = np.array([0, mean[1] + .004, mean[2] - .082])
        if self.aero:                                         # a low bar under the elbows
            elbows = z["elbows"].astype(float)
            pads = {s: elbows[i] - [0, .052, -.035] for i, s in enumerate((1, -1))}
            bar = np.array([0, elbows[:, 1].mean() - .135, elbows[:, 2].mean() + .075])
        steer = np.array([0, math.sin(math.radians(73)), -math.cos(math.radians(73))])
        stem = np.array([0, bar[1] - .012, bar[2] - .10])
        crown = stem - steer * (stem[1] - self.fork_y) / steer[1]
        crown[2] = np.clip(crown[2], .37, .56)
        self.FRONT = np.array([0, self.RADIUS, crown[2] + .043 + (self.fork_y - self.RADIUS) / math.tan(math.radians(73))])
        head_top = crown + steer * np.clip((stem[1] - self.fork_y) / steer[1] - .035, .10, .24)
        tube([crown + steer * .015, head_top], [.026, .022], paint)
        tube([self.bb, crown + steer * .045], [.029, .026], paint)
        tube([seat_top - lean * .015, head_top - steer * .03], [.016, .020], paint)
        tube([self.bb, seat_top + lean * .012], [.022, .0165], paint)
        tube([self.bb - [.045, 0, 0], self.bb + [.045, 0, 0]], .024, carbon)
        for s in (-1, 1):
            tube([self.bb + [s * .030, 0, -.02], self.bb + [s * .045, .02, -.12], self.REAR + [s * .066, 0, 0]], [.015, .011, .008], paint, smooth=True)
            tube([seat_top - lean * .16 + [s * .012, 0, 0], self.REAR + [s * .040, .28, .09], self.REAR + [s * .066, 0, 0]], [.010, .008, .007], paint, smooth=True)
            tube([crown + [s * .012, .004, 0], crown + [s * .038, -.03, .002], self.FRONT + [s * .050, 0, 0]], [.017, .015, .008], paint, smooth=True)
        # bar and stem, from the hands
        points = []
        if self.aero:
            for i, s in enumerate((1, -1)):
                grip, pad = knuckles[i], pads[s]
                box(pad - [0, .010, 0], (.085, .014, .105), rubber, "pad", .006)
                tube([[s * .055, bar[1], bar[2]], [s * .06, .5 * (bar[1] + pad[1]), pad[2]], pad - [0, .016, 0]], .011, carbon, smooth=True)
                way = (grip - pad) * [0, 1, 1]
                way /= np.linalg.norm(way)
                tube([pad + [0, -.024, -.03], pad + [s * -.012, -.024, .06], grip * [1, 0, 0] + (pad + [0, -.020, 0]) * [0, 1, 1] + way * .20, grip - way * .02, grip + way * .055], [.011, .011, .011, .012, .012], carbon, smooth=True)
                points.append([[s * .02, bar[1], bar[2]], [s * .10, bar[1], bar[2] + .012], [s * .185, bar[1] - .004, bar[2] + .035], [s * .205, bar[1] - .010, bar[2] + .10], [s * .205, bar[1] - .004, bar[2] + .175]])
                tube([points[-1][3], points[-1][4]], .0165, rubber)
        for s in (-1, 1) if not self.aero else ():
            shape = [[s * half, bar[1], bar[2] + .020], [s * half, bar[1] - .004, bar[2] + .062], [s * half, bar[1] - .045, bar[2] + .088], [s * half, bar[1] - .100, bar[2] + .060], [s * half, bar[1] - .128, bar[2] + .010], [s * half, bar[1] - .132, bar[2] - .045]]
            points.append([[s * half * .3, bar[1], bar[2]], [s * half * .82, bar[1], bar[2]], [s * half, bar[1], bar[2]], *shape])
            h = np.array([s * half, 0, 0]) + hood[s] * [0, 1, 1]
            tube([[s * half, bar[1] - .002, bar[2] + .045], h - along * .01, h + along * .045, h + along * .066 + [0, .022, 0]], [.017, .0175, .017, .013], rubber, smooth=True)
            tube([h + along * .055, h + along * .078 + [0, -.05, 0], h + along * .06 + [0, -.115, -.012]], [.007, .006, .005], carbon, smooth=True)
        tube(points[0][::-1] + points[1], .0148, carbon if self.aero else rubber, "bar", smooth=True)
        stem = crown + steer * max((stem[1] - self.fork_y) / steer[1], .12)
        tube([head_top, stem + steer * .018], .0185, carbon)
        tube([stem, bar], [.0165, .0165], carbon)
        # wheels
        self.wheels = [self.wheel(c, rear) for c, rear in ((self.REAR, True), (self.FRONT, False))]
        # chain, drawn still
        r, q = .094, .031
        tube([[-.045, self.bb[1] + r, 0], [-.045, self.REAR[1] + q, self.REAR[2]]], .0032, metal)
        tube([[-.045, self.bb[1] - r, 0], [-.045, self.REAR[1] - .085, self.REAR[2] + .035]], .0032, metal)
        tube([self.REAR + [-.045, -.01, 0], self.REAR + [-.052, -.055, .02], self.REAR + [-.050, -.125, .025]], [.014, .012, .012], carbon, smooth=True)
        # cranks turn around the bottom bracket, pedals stay under the shoes
        origin = np.zeros(3)
        self.turning = [tube(ring([-.045, 0, 0], .096), .003, metal, closed=True), tube(ring([-.045, 0, 0], .080), .007, carbon, closed=True)]
        for a in range(4):
            u = np.array([0, math.cos(a * math.pi / 2 + .4), math.sin(a * math.pi / 2 + .4)])
            self.turning.append(tube([origin + [-.045, 0, 0], u * .085 + [-.045, 0, 0]], [.014, .008], carbon))
        for s, d in ((-1, 1), (1, -1)):                       # right crank up at angle 0
            self.turning.append(tube([[s * .058, 0, 0], [s * .072, d * self.crank, 0]], [.016, .012], carbon))
            self.turning.append(tube([[s * .066, d * self.crank, 0], [s * (self.pedal_width + .01), d * self.crank, 0]], .006, metal))
        self.pedals = {s: box((s * self.pedal_width, 0, 0), (.062, .014, .068), carbon, "pedal", .005) for s in (-1, 1)}
        if trainer:
            axle, dark = self.REAR[1], material("trainer", (.035, .036, .04), .45)
            for s in (-1, 1):
                for dz in (-.30, .16):
                    tube([[s * .085, axle, self.REAR[2]], [s * .30, .02, self.REAR[2] + dz]], .016, dark)
                tube([[s * .070, axle, self.REAR[2]], [s * .11, axle, self.REAR[2]]], .020, metal)
            for dz in (-.30, .16):
                tube([[-.33, .02, self.REAR[2] + dz], [.33, .02, self.REAR[2] + dz]], .018, dark)
            tube([[-.07, .045, self.REAR[2] - .30], [.07, .045, self.REAR[2] - .30]], .032, metal)
            box((0, .0, .585), (.12, .012, .30), dark, "block", .004)
        moving = set(self.turning) | set(self.pedals.values()) | {o for _, _, parts in self.wheels for o in parts}
        self.still = [(o, o.matrix_world.copy()) for o in set(bpy.data.objects) - before - moving]

    def wheel(self, centre, rear):
        parts = [tube(ring([0, 0, 0], self.RADIUS - .0125), .0125, self.rubber, closed=True), tube([[-.055, 0, 0], [.055, 0, 0]], .016 if rear else .012, self.carbon)]
        r = np.array([self.RADIUS - .024, self.RADIUS - .035, self.RADIUS - .068 if not self.aero else .03 if rear else self.RADIUS - .10])          # deep rim, or a disc
        a = np.linspace(0, 2 * np.pi, 73)[:-1]
        profile = [(r[0], .010), (r[1], .0125), (r[2], .002), (r[2], -.002), (r[1], -.0125), (r[0], -.010)]
        rows = np.concatenate([np.stack([np.full(72, x), q * np.cos(a), q * np.sin(a)], 1) for q, x in profile])
        m = len(profile)
        parts.append(mesh_object("rim", rows, [(72 * i + k, 72 * i + (k + 1) % 72, 72 * ((i + 1) % m) + (k + 1) % 72, 72 * ((i + 1) % m) + k) for i in range(m) for k in range(72)], self.carbon))
        for k in range(0 if self.aero and rear else 20):
            t, s = 2 * np.pi * k / 20, 1 if k % 2 else -1
            hub = np.array([s * .025, .018 * math.cos(t + .8 * s), .018 * math.sin(t + .8 * s)])
            parts.append(tube([hub, [0, (r[2]) * math.cos(t), r[2] * math.sin(t)]], .0011, self.metal))
        if rear:
            parts += [tube(ring([-.045 + .004 * i, 0, 0], .028 + .003 * i, 40), .0025, self.metal, closed=True) for i in range(5)]
        for o in parts:
            o.matrix_world = Matrix.Translation(to_blender(centre))
        return centre, rear, parts

    def frame(self, crank_deg, pitch, travelled, lean=0.):
        c, s = math.cos(lean), math.sin(lean)
        over = pose(np.array([[c, s, 0], [-s, c, 0], [0, 0, 1.]]), np.zeros(3))          # around the line where the wheels touch the ground
        if lean:
            for o, place in self.still:
                o.matrix_world = over @ place
        turn = lambda a: np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
        a = math.radians(crank_deg)
        for o in self.turning:
            o.matrix_world = over @ pose(turn(a), self.bb)
        for s, o in self.pedals.items():
            t = a if s < 0 else a + math.pi
            o.matrix_world = over @ pose(turn(pitch[s]), self.bb + [0, self.crank * math.cos(t), self.crank * math.sin(t)])
        for centre, rear, parts in self.wheels:
            angle = 2.6 * a if self.trainer and rear else travelled / self.RADIUS
            for o in parts:
                o.matrix_world = over @ pose(turn(angle), centre)


def textured(name, scale, noise_scale, dark, light, rough=.8):
    """Ground made of noise: no image file needed."""
    m = material(name, light, rough)
    t = m.node_tree
    where, noise, ramp = (t.nodes.new(f"ShaderNode{k}") for k in ("TexCoord", "TexNoise", "ValToRGB"))
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = noise_scale * scale, 8.
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = .35, .68
    t.links.new(where.outputs["Object"], noise.inputs["Vector"])
    t.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    t.links.new(ramp.outputs["Color"], t.nodes["Principled BSDF"].inputs["Base Color"])
    bump = t.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .35, .004
    t.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    t.links.new(bump.outputs["Normal"], t.nodes["Principled BSDF"].inputs["Normal"])
    return m


def tiled(name, one, two, joint, width, height, gap, rough=.8, flat=False):
    """Bricks or floor boards."""
    m = material(name, one, rough)
    t = m.node_tree
    where, turn, brick, bump = (t.nodes.new(f"ShaderNode{k}") for k in ("TexCoord", "Mapping", "TexBrick", "Bump"))
    # the pattern lies in the X-Y plane of its coordinates: floors keep it, walls stand it up
    if not flat:
        split, add, combine = (t.nodes.new(f"ShaderNode{k}") for k in ("SeparateXYZ", "Math", "CombineXYZ"))
        t.links.new(where.outputs["Object"], split.inputs[0])
        t.links.new(split.outputs["X"], add.inputs[0])
        t.links.new(split.outputs["Y"], add.inputs[1])
        t.links.new(add.outputs[0], combine.inputs["X"])
        t.links.new(split.outputs["Z"], combine.inputs["Y"])
        t.links.new(combine.outputs[0], turn.inputs["Vector"])
    else:
        t.links.new(where.outputs["Object"], turn.inputs["Vector"])
    t.links.new(turn.outputs["Vector"], brick.inputs["Vector"])
    for k, v in {"Color1": (*one, 1), "Color2": (*two, 1), "Mortar": (*joint, 1), "Scale": 1., "Mortar Size": gap, "Brick Width": width, "Row Height": height}.items():
        brick.inputs[k].default_value = v
    t.links.new(brick.outputs["Color"], t.nodes["Principled BSDF"].inputs["Base Color"])
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value, bump.invert = .5, .004, True
    t.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    t.links.new(bump.outputs["Normal"], t.nodes["Principled BSDF"].inputs["Normal"])
    return m


class Scenery:
    LOOP = 96.

    def __init__(self, scene, rng, half_x=5., half_z=6., seats=()):
        self.moving, self.belt = [], []
        self.seen_from = {s: max([s * p[0] for p in seats], default=0.) for s in (-1, 1)}         # how far the cameras stand on each side
        outside = scene in ("road", "track", "path")
        sc = bpy.context.scene
        world = bpy.data.worlds.new("world")
        sc.world, world.use_nodes = world, True
        back = world.node_tree.nodes["Background"]
        if outside:
            sky = world.node_tree.nodes.new("ShaderNodeTexSky")
            sky.sun_elevation, sky.sun_rotation = math.radians(rng.uniform(25, 60)), rng.uniform(0, 6.28)
            sky.sun_intensity = .35
            world.node_tree.links.new(sky.outputs[0], back.inputs["Color"])
            back.inputs["Strength"].default_value = .23 if scene == "path" else .16         # more sky under the trees
        else:
            back.inputs["Color"].default_value, back.inputs["Strength"].default_value = (.80, .87, 1., 1), .55
        if outside:
            getattr(self, scene)(rng)
            return
        tone = [(.60, .62, .65), (.50, .56, .62), (.64, .60, .55), (.30, .32, .35)][rng.integers(4)]
        if scene == "studio":                               # floor that curves up into the wall, on both sides
            n = np.linspace(0, np.pi / 2, 12)
            r, half = 1.6, 3.4
            arc = np.stack([half + r * np.sin(n), r - r * np.cos(n)], 1)
            line = np.concatenate([[[-half - r, 4.5]], (arc * [-1, 1])[::-1], arc, [[half + r, 4.5]]])
            rows = np.concatenate([np.stack([line[:, 0], line[:, 1], np.full(len(line), zz)], 1) for zz in (-7., 7.)])
            m = len(line)
            mesh_object("backdrop", rows, [(i, i + 1, m + i + 1, m + i) for i in range(m - 1)], material("backdrop", tone, .85))
            for zz in (-5.2, 5.2):
                box((0, 1.5, zz), (14, 9, .1), material("wall", tone, .9))
        elif scene == "lab":
            self.lab(rng, half_x, half_z)
        else:
            self.room(scene, rng)
        for x, zz, power in ((-1.8, 1.8, 95), (1.9, 1.5, 80), (0, -2.0, 55)):
            light = bpy.data.lights.new("lamp", "AREA")
            light.energy, light.size, light.color = power * {"clinic": 1.45, "home": 1.35, "studio": 1., "lab": 1.5}.get(scene, .75) * rng.uniform(.8, 1.25), 1.5, (1, .965, .92)
            o = bpy.data.objects.new("lamp", light)
            o.location = to_blender([x, 2.95 if scene in ("clinic", "home") else 3.1, zz])
            sc.collection.objects.link(o)

    def lab(self, rng, wide=5., long=6.):
        """Motion laboratory, 10 m by 12 m or more: a rubber lane with two force plates, and infrared cameras under the ceiling."""
        black, steel, white = material("black", (.02, .02, .022), .6), material("steel", (.42, .43, .45), .4, .8), material("white", (.80, .80, .79), .8)
        lane = [(.03, .07, .16), (.035, .036, .04), (.20, .05, .035), (.03, .10, .07)][rng.integers(4)]
        box((0, -.05, 0), (2 * wide, .1, 2 * long), textured("floor", 1., 60., (.42, .43, .44), (.50, .51, .52), .45))
        box((0, .002, 0), (1.9, .008, 2 * long - .2), textured("lane", 1., 120., tuple(c * .8 for c in lane), tuple(c * 1.25 for c in lane), .85))
        for x in (-.90, .90):
            box((x, .0035, 0), (.05, .008, 2 * long - .2), white)
        for x, z in ((-.22, .25), (.22, -.40)):
            box((x, .004, z), (.40, .008, .60), steel, "plate", .002)
        low = material("panel", tuple(np.array(lane) * .7 + .10), .8)
        rail_x, rail_z = wide - .4, long - .4
        for x in (-wide, wide):
            box((x, 1.7, 0), (.1, 3.5, 2 * long), white)
            box((x * (1 - .055 / wide), .5, 0), (.02, 1., 2 * long), low)
            tube([[np.sign(x) * rail_x, 2.95, -rail_z], [np.sign(x) * rail_x, 2.95, rail_z]], .03, black)
        for z in (-long, long):
            box((0, 1.7, z), (2 * wide, 3.5, .1), white)
            box((0, .5, z * (1 - .055 / long)), (2 * wide, 1., .02), low)
            tube([[-rail_x, 2.95, np.sign(z) * rail_z], [rail_x, 2.95, np.sign(z) * rail_z]], .03, black)
        box((0, 3.45, 0), (2 * wide, .1, 2 * long), white)
        glow = material("infrared", (.3, .02, .02), .3)
        glow.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1., .06, .03, 1)
        glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.2
        for x, z in ((-rail_x, -4), (-rail_x, 0), (-rail_x, 4), (rail_x, -4), (rail_x, 0), (rail_x, 4), (-2, -rail_z), (2, -rail_z), (-2, rail_z), (2, rail_z)):
            at = np.array([x, 2.78, z])
            aim = np.array([0, .9, 0]) - at
            aim /= np.linalg.norm(aim)
            tube([at - aim * .07, at + aim * .05], .055, black)
            tube([at + aim * .05, at + aim * .056], .045, glow)
            tube([at, [x, 2.95, z]], .012, black)

    def tripods(self, cameras):
        """The other cameras can be seen, as in a real laboratory."""
        black, glass = material("tripod", (.02, .02, .022), .5), material("lens", (.01, .01, .02), .1, coat=1.)
        self.stands = {}
        for c in cameras:
            p, r = np.array(c["position"]), np.array(c["rotation"])
            hub, parts = p - [0, .30, 0], []
            for a in np.radians([90, 210, 330]):
                parts.append(tube([hub, [p[0] + .36 * math.cos(a), .01, p[2] + .36 * math.sin(a)]], [.013, .009], black))
            parts.append(tube([hub, p - [0, .04, 0]], .012, black))
            body = box((0, 0, 0), (.13, .085, .06), black, "camera body", .008)
            body.matrix_world = pose(r.T @ np.diag([1., -1., -1.]), p - r[2] * .05)
            self.stands[c["name"]] = [*parts, body, tube([p - r[2] * .03, p + r[2] * .03], .03, black), tube([p + r[2] * .03, p + r[2] * .032], .024, glass)]

    def film_from(self, name):
        for other, parts in getattr(self, "stands", {}).items():
            for o in parts:
                o.hide_render = other == name

    def room(self, scene, rng):
        """A furnished room, 6.6 m wide and 11 m long. Colours, posters and objects change with the seed."""
        pick = lambda *options: options[rng.integers(len(options))]
        wood, white, black, steel = material("wood", (.36, .20, .10), .5), material("white", (.78, .78, .76), .5), material("black", (.025, .025, .028), .6), material("steel", (.5, .5, .52), .35, .9)
        side = lambda x: "side_l" if x > 0 else "side_r"
        paint = {"clinic": pick((.80, .79, .76), (.70, .79, .80), (.78, .82, .74)), "gym": pick((.55, .56, .58), (.22, .24, .27), (.74, .74, .72)),
                 "home": pick((.80, .76, .68), (.58, .66, .62), (.76, .66, .60), (.62, .68, .76)), "workshop": pick((.62, .60, .56), (.40, .44, .48))}[scene]
        walls = material("wall", paint, .9)
        bricks = tiled("bricks", (.33, .13, .085), (.24, .095, .065), (.50, .48, .45), .25, .08, .012, .9)
        floors = {"clinic": lambda: textured("floor", 1., 60., (.30, .32, .33), (.38, .40, .41), .4), "gym": lambda: textured("floor", 1., 90., (.018, .018, .020), (.075, .075, .080), .75),
                  "home": lambda: tiled("parquet", (.36, .20, .10), (.28, .15, .075), (.10, .055, .03), 1.1, .14, .003, .38, flat=True), "workshop": lambda: textured("floor", 1., 9., (.20, .20, .195), (.32, .315, .30), .5)}
        box((0, -.05, 0), (9, .1, 11), floors[scene]())
        for x in (-3.3, 3.3):
            box((x, 1.5, 0), (.1, 3.2, 11), bricks if scene == "workshop" and x > 0 or scene == "gym" and x < 0 else walls, side(x))
            box((x * .982, .05, 0), (.02, .10, 11), white, side(x))
        box((0, 1.5, -4.6), (9, 3.2, .1), bricks if scene == "workshop" else walls)
        box((0, 1.5, 5.5), (9, 3.2, .1), walls)
        box((0, 3.1, 0), (9, .1, 11), material("ceiling", (.8, .8, .8), .9)) if scene in ("clinic", "home") else None

        def poster(x, z, w, h):
            box((x * .975, 1.7, z), (.03, h + .06, w + .06), black, side(x))
            box((x * .968, 1.7, z), (.03, h, w), textured("poster", 1., rng.uniform(1.5, 5), tuple(rng.uniform(.02, .5, 3)), tuple(rng.uniform(.3, .9, 3)), .5), side(x))

        def window(x):
            box((x, 1.65, -4.53), (1.7, 1.4, .05), white)
            glass = material("window", (.8, .9, 1.), .1)
            glass.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (.75, .88, 1., 1)
            glass.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 1.6
            for dx in (-.41, .41):
                box((x + dx, 1.65, -4.50), (.74, 1.24, .04), glass)

        def ball(x, r, z, colour):
            u = rng.normal(size=(500, 3))
            shell([np.array([x, r, z]) + r * u / np.linalg.norm(u, axis=1, keepdims=True)], material("ball", colour, .35), .02, 0., 2)

        def plant(x, z, size):
            tube([[x, 0, z], [x, .30 * size, z]], [.11 * size, .15 * size], material("pot", pick((.55, .25, .14), (.8, .8, .78), (.08, .09, .10)), .7))
            leaf = material("leaf", (.05, .16, .04), .5)
            for _ in range(26):
                a, reach, top = rng.uniform(0, 6.28), rng.uniform(.18, .42) * size, rng.uniform(.6, 1.15) * size
                tube([[x, .28 * size, z], [x + .4 * reach * math.cos(a), top, z + .4 * reach * math.sin(a)], [x + reach * math.cos(a), top * .82, z + reach * math.sin(a)]], [.006, .020 * size, .002], leaf, smooth=True)

        def shelf(x, z, w, h):
            for y in np.linspace(.03, h, 5):
                box((x, y, z), (.30, .03, w), wood, side(x))
            for dz in (-w / 2, w / 2):
                box((x, h / 2, z + dz), (.30, h, .03), wood, side(x))
            for y in np.linspace(.03, h, 5)[:-1]:
                at = z - w / 2 + .05
                while at < z + w / 2 - .08:
                    thick, tall = rng.uniform(.025, .06), rng.uniform(.6, .92) * (h / 4 - .05)
                    if rng.random() < .85:
                        box((x, y + .015 + tall / 2, at + thick / 2), (.20, tall, thick * .92), material("book", tuple(rng.uniform(.03, .6, 3)), .7), side(x))
                    at += thick
        back = float(rng.uniform(-.8, .8))
        if scene == "clinic":
            window(1.4 * pick(-1, 1))
            for x in (-3.3, 3.3):
                poster(x, rng.uniform(.4, 1.4), 1.0, .75)
                box((x * .93, .42, -1.9), (.42, .84, 1.5), wood, side(x), .006)
            box((back, .62, -3.7), (1.9, .10, .68), material("couch", pick((.05, .22, .36), (.10, .30, .24), (.03, .03, .035)), .5), "table", .03)
            for dx in (-.8, .8):
                for dz in (-.26, .26):
                    tube([[back + dx, 0, -3.7 + dz], [back + dx, .58, -3.7 + dz]], .022, white)
            for i, r in enumerate((.32, .28)):
                ball(back + pick(-1.6, 1.6) + .7 * i, r, -3.3 + .5 * i, pick((.05, .22, .50), (.55, .12, .08), (.10, .35, .16), (.45, .45, .47)))
        elif scene == "gym":
            box((0, 1.45, -4.53), (5.2, 1.9, .03), material("mirror", (.92, .92, .92), .02, 1.))
            for tier, y in enumerate((.35, .72)):
                box((back, y, -4.1), (2.6, .04, .36), steel)
                for k in range(8):
                    r = .055 + .012 * (k % 4) + .012 * (1 - tier)
                    for dz in (-.09, .09):
                        tube([[back - 1.1 + .31 * k, y + r + .02, -4.1 + dz - .035], [back - 1.1 + .31 * k, y + r + .02, -4.1 + dz + .035]], r, black)
                    tube([[back - 1.1 + .31 * k, y + r + .02, -4.2], [back - 1.1 + .31 * k, y + r + .02, -4.0]], .015, steel)
            for dx in (-1.25, 1.25):
                box((back + dx, .38, -4.1), (.06, .76, .40), black)
            x = pick(-2.5, 2.5)
            for dz in (-.6, .6):                               # squat rack
                for dx in (-.35, .35):
                    box((x + dx, 1.15, -2.7 + dz), (.07, 2.3, .07), black)
                box((x, 2.27, -2.7 + dz), (.77, .07, .07), black)
            tube([[x + .40, 1.32, -3.7], [x + .40, 1.32, -1.7]], .014, steel)
            for dz, colour in ((-.86, pick((.45, .03, .03), (.03, .10, .38))), (.86, (.03, .03, .03))):
                tube([[x + .40, 1.32, -2.7 + dz - .025], [x + .40, 1.32, -2.7 + dz + .025]], .22, material("plate", colour, .5))
            ball(-x * .85, .33, -3.2, pick((.05, .22, .50), (.45, .45, .47), (.40, .08, .07)))
        elif scene == "home":
            window(back)
            curtain = material("curtain", tuple(np.array(pick((.55, .50, .42), (.18, .26, .34), (.45, .22, .16)))), .95)
            for s in (-1, 1):
                for k in range(7):
                    tube([[back + s * (.95 + .055 * k), .25, -4.44 - .02 * (k % 2)], [back + s * (.95 + .055 * k), 2.55, -4.44 - .02 * (k % 2)]], .036, curtain)
            rug = tuple(rng.uniform(.08, .55, 3))
            box((0, .006, 0), (2.0, .012, 2.7), textured("rug", 1., 45., tuple(c * .7 for c in rug), rug, 1.), "rug", .004)
            x, cloth = pick(-2.65, 2.65), material("sofa", pick((.20, .24, .28), (.42, .36, .28), (.10, .20, .18), (.36, .12, .08)), .95)
            for centre, size in (((x, .24, -1.6), (.86, .34, 2.0)), ((x * 1.13, .55, -1.6), (.24, .62, 2.0)), ((x, .40, -2.6), (.86, .48, .20)), ((x, .40, -.6), (.86, .48, .20))):
                box(centre, size, cloth, side(x), .05)
            for dz in (-2.05, -1.15):
                box((x * .98, .47, dz), (.66, .16, .84), cloth, side(x), .05)
            shelf(-x * 1.17, -2.2, 1.5, 1.9)
            for s in (-3.3, 3.3):
                poster(s, rng.uniform(.8, 1.6), .7, .9)
            plant(back + pick(-1, 1) * 2.0, -4.0, rng.uniform(.9, 1.3))
        else:                                                  # bike workshop
            bench = pick(-1, 1) * 2.75
            box((bench, .88, -1.7), (.70, .06, 2.4), wood, side(bench))
            for dz in (-2.8, -.6):
                box((bench, .43, dz), (.60, .84, .06), black, side(bench))
            box((bench * 1.17, 1.65, -1.7), (.03, .95, 2.3), material("board", (.12, .13, .14), .8), side(bench))
            for k in range(13):                                # tools on the board
                z, l = -2.75 + .17 * k, rng.uniform(.14, .34)
                tube([[bench * 1.155, 2.0, z], [bench * 1.155, 2.0 - l, z]], [.013, .009], pick(steel, material("handle", tuple(rng.uniform(.05, .7, 3)), .5)), side(bench))
            for i in range(4):                                 # wheels hanging on the back wall
                x, r = back - 1.5 + .95 * i, .33
                tube(ring([0, 0, 0], r, 60)[:, [2, 1, 0]] + [x, 1.95, -4.47], .014, black, closed=True)
                for a in np.linspace(0, np.pi, 8, endpoint=False):
                    d = np.array([math.cos(a) * r, math.sin(a) * r, 0])
                    tube([np.array([x, 1.95, -4.47]) - d, np.array([x, 1.95, -4.47]) + d], .0014, steel)
            for k in range(3):
                box((back + .55 * k - .5, .20, -4.15), (.48, .40, .42), material("crate", tuple(np.array((.42, .28, .16)) * rng.uniform(.7, 1.1)), .85), "crate", .004)
            poster(-bench / 2.75 * 3.3, rng.uniform(-.5, 1.2), .9, 1.2)

    def add(self, o, z):
        o["z"] = float(z)
        self.moving.append((o, o.location.y, float(z)))
        return o

    def strips(self, bands, tile=6.):
        """Bands of ground along the way: (from x, to x, top, material)."""
        for k in range(int(self.LOOP / tile)):
            z = k * tile - self.LOOP / 2 + tile / 2
            for a, b, top, mat in bands:
                self.add(box(((a + b) / 2, top - .05, z), (b - a, .10, tile), mat), z)

    def copy(self, source, at, scale, turn, z):
        o = bpy.data.objects.new(source.name, source.data)
        bpy.context.scene.collection.objects.link(o)
        o.location, o.scale, o.rotation_euler = to_blender(at), (scale, scale, scale), (0, 0, turn)
        return self.add(o, z)

    def grass(self):
        return textured("grass", 1., 14., (.030, .065, .014), (.17, .22, .07), .95)

    def track(self, rng):
        """Athletics track: eight lanes of 1.22 m, the grass of the infield on the left, steps for the public on the right."""
        loop, lane = self.LOOP, 1.22
        red = [(.30, .055, .030), (.33, .07, .035), (.05, .11, .30)][rng.choice(3, p=[.45, .35, .2])]
        tartan = textured("tartan", 1., 160., tuple(c * .72 for c in red), tuple(c * 1.2 for c in red), .9)
        inner = lane * (1.5 if rng.integers(2) else 2.5)      # second or third lane
        outer = inner - 8 * lane
        concrete, white = textured("concrete", 1., 20., (.26, .26, .25), (.36, .355, .34), .9), material("line", (.80, .80, .78), .7)
        mown = [textured("mown", 1., 30., a, b, .95) for a, b in (((.035, .10, .018), (.075, .17, .04)), ((.05, .13, .025), (.10, .21, .055)))]
        self.strips([(outer, inner, 0., tartan), (outer - 2.2, outer, -.005, concrete), (-60, outer - 2.2, -.02, self.grass())])
        for k in range(int(loop / 6)):                        # mown in bands
            z = k * 6 - loop / 2 + 3
            self.add(box((inner + 20, -.06, z), (40, .10, 6.), mown[k % 2]), z)
            for i in range(9):
                self.add(box((inner - i * lane, .003, z), (.05, .006, 6.), white), z)
            self.add(box((inner + .03, .022, z), (.05, .05, 6.), white), z)
        steel, seat = material("rail", (.55, .56, .58), .4, .8), [material("seat", c, .6) for c in ((.05, .13, .35), (.55, .55, .54))]
        for k in range(int(loop / 3)):                        # fence
            z = k * 3 - loop / 2 + 1.5
            self.add(tube([[outer - 1.9, 0, z], [outer - 1.9, 1.05, z]], .025, steel), z)
            for y in (.55, 1.05):
                self.add(tube([[outer - 1.9, y, z - 1.5], [outer - 1.9, y, z + 1.5]], .02, steel), z)
        for k in range(0, int(loop / 24)):                    # steps for the public
            z = k * 24 - loop / 2 + 12 + rng.uniform(-2, 2)
            for step in range(6):
                x = outer - 4.2 - .8 * step
                self.add(box((x, .20 + .2 * step, z), (.8, .40 + .4 * step, 15.), concrete), z)
                self.add(box((x - .1, .45 + .4 * step, z), (.36, .06, 14.6), seat[step % 2]), z)
        for k in range(4):                                    # floodlights
            for x in (inner + 38, outer - 11):
                z = k * 24 - loop / 2 + 24
                self.add(tube([[x, 0, z], [x, 14, z]], [.16, .09], steel), z)
                self.add(box((x, 14.2, z), (.4, 1.3, 2.6), steel), z)
        self.trees(rng, [(-1, -outer + 13, 40, 44), (1, inner + 41, 56, 40)])

    def path(self, rng):
        """A trail: earth and gravel with uneven edges, tufts of grass, stones and trees close by."""
        loop, two_pi = self.LOOP, 2 * np.pi
        earth = [((.10, .065, .038), (.26, .185, .12)), ((.20, .18, .15), (.42, .39, .33)), ((.16, .10, .055), (.34, .23, .13))][rng.integers(3)]
        dirt, grass = textured("earth", 1., 22., *earth, .95), self.grass()
        waves = {s: [(a, rng.integers(3, 40), rng.uniform(0, 6.28)) for a in (.10, .08, .06, .05, .04)] for s in (-1, 1)}
        edge = lambda s, z: s * (1.05 + sum(a * np.sin(two_pi * m * z / loop + f) for a, m, f in waves[s]))
        self.strips([(-60, 60, -.012, grass)])
        for k in range(int(loop / 6)):
            z = np.linspace(k * 6 - loop / 2, k * 6 - loop / 2 + 6, 41)
            x = np.stack([edge(-1, z), .55 * edge(-1, z), 0 * z, .55 * edge(1, z), edge(1, z)], 1)
            y = np.tile([-.014, 0., 0., 0., -.014], (len(z), 1))
            rows = np.stack([x, y, np.repeat(z[:, None], 5, 1)], -1).reshape(-1, 3)
            quads = [(5 * i + j, 5 * i + j + 1, 5 * i + j + 6, 5 * i + j + 5) for i in range(len(z) - 1) for j in range(4)]
            self.add(mesh_object("trail", rows, quads, dirt), k * 6 - loop / 2 + 3)
        tufts, stones = [], []
        for q in range(5):                                    # a tuft is a bunch of bent blades
            n = 70
            root, a, tall = rng.normal(0, .10, (n, 2)), rng.uniform(0, two_pi, n), rng.uniform(.07, .24, n)
            out, wide = np.stack([np.cos(a), np.sin(a)], 1), .0035
            points = []
            for t, w in ((0, 1.), (.5, .8), (1., .05)):
                m = root + out * (.38 * tall * t ** 2)[:, None]
                for s in (-1, 1):
                    points.append(np.stack([m[:, 0] - s * out[:, 1] * wide * w, tall * t * (1 - .15 * t), m[:, 1] + s * out[:, 0] * wide * w], 1))
            v = np.stack(points, 1).reshape(-1, 3)
            quads = [(6 * i + 2 * j, 6 * i + 2 * j + 1, 6 * i + 2 * j + 3, 6 * i + 2 * j + 2) for i in range(n) for j in range(2)]
            o = mesh_object("tuft", v, quads, material("blade", [(.07, .14, .025), (.12, .19, .04), (.20, .20, .06), (.05, .11, .02), (.15, .17, .05)][q], .8), False)
            o.hide_render = True
            tufts.append(o)
        for q in range(4):
            u = rng.normal(size=(26, 3))
            o = shell([u / np.linalg.norm(u, axis=1, keepdims=True) * rng.uniform(.75, 1.1, (26, 1)) * [.05, .03, .045]], material("stone", tuple(np.array((.30, .28, .25)) * rng.uniform(.6, 1.2)), .9), .008, 0., 2, "stone")
            o.hide_render = True
            stones.append(o)
        for s in (-1, 1):
            for z in rng.uniform(-loop / 2, loop / 2, 420):
                x = edge(s, z) + s * abs(rng.normal(0, 1.)) * 1.3
                self.copy(tufts[rng.integers(5)], [x, -.015, z], rng.uniform(.6, 1.5), rng.uniform(0, 6.28), z)
            for z in rng.uniform(-loop / 2, loop / 2, 70):
                x = edge(s, z) * rng.uniform(.86, 1.25)
                self.copy(stones[rng.integers(4)], [x, 0, z], rng.uniform(.25, 1.1), rng.uniform(0, 6.28), z)
        self.trees(rng, [(s, a, b, n) for s in (-1, 1) for a, b, n in ((6.2, 10, 18), (11, 30, 46))])

    def treadmill(self, rng, deck):
        """The belt is `deck` metres above the floor. Its marks go by at the running speed."""
        black, grey, steel = material("frame", (.03, .03, .033), .45), material("cover", (.20, .21, .22), .4), material("steel", (.5, .5, .52), .35, .9)
        belt, mark = textured("belt", 1., 260., (.012, .012, .013), (.040, .040, .042), .85), material("mark", (.62, .62, .60), .7)
        self.reach = (-.98, .80)                               # both ends of the belt
        middle, long = np.mean(self.reach), self.reach[1] - self.reach[0]
        box((0, deck - .055, middle), (.54, .10, long), belt, "belt", .02)
        for x in (-.335, .335):
            box((x, deck - .045, middle), (.13, .115, long + .10), grey, "side", .012)
            box((x, deck * .3, middle), (.05, deck * .6, long * .9), black)
            tube([[x, deck, .62], [x * 1.02, deck + .60, .74], [x * 1.02, deck + 1.02, .84]], .026, steel, smooth=True)
            tube([[x * 1.02, deck + .93, .84], [x * 1.02, deck + .90, .62], [x * 1.02, deck + .86, .44]], .017, black, smooth=True)
        box((0, deck + .02, self.reach[1] + .13), (.74, .19, .32), grey, "motor", .05)
        box((0, deck + 1.06, .87), (.72, .19, .05), black, "console", .02)
        lit = material("screen", (.02, .05, .08), .2)
        lit.node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (.15, .5, .8, 1)
        lit.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = .8
        box((0, deck + 1.07, .842), (.30, .12, .006), lit)
        turn = 2 * long + .30                                  # length of the belt all the way round
        for z, w, x in ((0., .012, 0.), (turn * .5, .05, .17), (turn * .5 + .08, .05, .17)):
            self.belt.append((box((x, deck - .004, 0), (.50 if x == 0 else .12, .010, w), mark), z, turn, w))

    def road(self, rng):
        loop = self.LOOP
        tar, grass = textured("asphalt", 1., 70., (.055, .055, .058), (.12, .12, .122), .85), self.grass()
        self.strips([(-3.8, 3.8, 0., tar), (3.8, 34.2, .01, grass), (-34.2, -3.8, .01, grass)])
        white = material("line", (.80, .80, .78), .7)
        for k in range(int(loop / 8)):
            for x, length in ((-1.75, 3.), (3.4, 8.), (-3.5, 8.)):
                z = k * 8 - loop / 2 + 4
                self.add(box((x, .003, z), (.11, .006, length), white), z)
        self.trees(rng, [(s, a, b, n) for s in (-1, 1) for a, b, n in ((5.6, 9., 20), (11, 28, 34))])
        steel = material("rail", (.55, .56, .58), .4, .8)
        for k in range(int(loop / 4)):
            z = k * 4 - loop / 2 + 2
            for part in (box((-4.3, .62, z), (.05, .30, 4.), steel), box((-4.4, .3, z), (.10, .65, .12), steel)):
                self.add(part, z)

    def trees(self, rng, bands):
        """Trees along the way: (side, nearest, furthest, how many)."""
        loop = self.LOOP
        bark = material("bark", (.09, .06, .04), .95)
        trees = []
        for q in range(4):                                  # a tree is a cloud of leaves
            centres = np.stack([rng.normal(0, .8, 9), rng.uniform(2.6, 5., 9), rng.normal(0, .8, 9)], 1)
            u = rng.normal(size=(9, 700, 3))
            p = (centres[:, None] + u / np.linalg.norm(u, axis=-1, keepdims=True) * rng.uniform(.5, 1.2, (9, 700, 1))).reshape(-1, 3)
            a = rng.normal(size=p.shape); a /= np.linalg.norm(a, axis=1, keepdims=True)
            b = np.cross(a, rng.normal(size=p.shape)); b /= np.linalg.norm(b, axis=1, keepdims=True)
            t = rng.uniform(.07, .13, (len(p), 1))
            corners = np.stack([p - a * t, p - b * t * .6, p + a * t, p + b * t * .6], 1).reshape(-1, 3)
            leaf = material("leaf", [(.045, .11, .02), (.08, .14, .025), (.13, .13, .03), (.03, .08, .02)][q], .8)
            tree = mesh_object("tree", corners, np.arange(len(corners)).reshape(-1, 4), leaf, False)
            tree.hide_render = True
            trees.append(tree)
        for side, near, far, count in bands:
            back = max(0., self.seen_from[side] + 4.2 - near)  # behind the cameras: none inside a tree, no branch in the way
            near, far = near + back, far + back
            for z in np.linspace(-loop / 2, loop / 2, count, endpoint=False) + rng.uniform(-1.2, 1.2, count):
                e, x = rng.uniform(.8, 1.35), side * rng.uniform(near, far)
                self.copy(trees[rng.integers(4)], [x, 0, z], e, rng.uniform(0, 6.28), z)
                self.add(tube([[x, -.1, z], [x + .05, 3.2 * e, z]], [.14 * e, .07 * e], bark), z)

    def frame(self, travelled):
        for o, y0, z in self.moving:
            now = (z - travelled + self.LOOP / 2) % self.LOOP - self.LOOP / 2
            o.location.y = y0 - (now - z)
        for o, z, turn, wide in self.belt:
            now = self.reach[1] - (travelled - z) % turn
            o.location.y = -now
            o.hide_render = not self.reach[0] + wide < now < self.reach[1] - wide

    def clear_view(self, camera_x):
        """Hide the wall the camera stands behind."""
        for o in bpy.data.objects:
            if o.name.startswith("side_"):
                o.hide_render = (camera_x > 2.7 and o.name.startswith("side_l")) or (camera_x < -2.7 and o.name.startswith("side_r"))


def use_gpu(scene):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except TypeError:
            continue
        found = [d for d in prefs.devices if d.type == kind]
        if found:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return kind
    return "CPU"


def main(folder, xray=False, frames=None):
    folder = Path(folder)
    z, clip = dict(np.load(folder / "clip.npz")), json.loads((folder / "clip.json").read_text())
    look, quality = clip["look"], dict(clip["render"])
    zoom = 1.
    if xray and frames is None and quality["width"] > 960:     # shown small, next to the video
        zoom = 960 / quality["width"]
        quality = {**quality, "width": 960, "height": round(quality["height"] * zoom), "samples": min(16, quality["samples"])}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    device = use_gpu(sc)
    sc.cycles.samples, sc.cycles.use_denoising, sc.cycles.max_bounces, sc.cycles.transparent_max_bounces = quality["samples"], True, 5, 24
    sc.cycles.denoising_use_gpu = device != "CPU"
    sc.cycles.use_adaptive_sampling, sc.cycles.adaptive_threshold, sc.cycles.adaptive_min_samples = True, .05, 8       # a third faster, same picture
    sc.render.use_persistent_data, sc.render.threads_mode, sc.render.threads = True, "FIXED", quality.get("threads", 6)
    sc.view_settings.view_transform = "AgX"
    sc.render.resolution_x, sc.render.resolution_y = quality["width"], quality["height"]
    sc.render.image_settings.file_format, sc.render.image_settings.quality = "JPEG", 95
    rng = np.random.default_rng([clip["seed"], 7])
    scene = look.get("scene", "studio")
    seats = [c["position"] for c in clip.get("cameras", [])] or clip["camera_path"]["position"]
    far = np.abs(np.array(seats)).max(0)
    scenery = Scenery(scene, rng, max(5., far[0] + .7), max(6., far[2] + .7, clip.get("run_end", 0.) + 2.), seats)
    if clip.get("treadmill"):
        scenery.treadmill(rng, clip["deck"])
    athlete = Athlete(z, look, xray)
    bones = Bones(folder) if xray else None
    clothes = Clothes(z, look) if not xray else None
    bike = Bike(z, clip, scene != "road") if clip["sport"] == "cycling" else None
    held = Held(z, clip["settings"]["motion"]) if "held" in z else None
    cam = bpy.data.cameras.new("camera")
    cam.sensor_width, cam.sensor_fit, cam.clip_start = 36., "HORIZONTAL", .05
    eye = bpy.data.objects.new("camera", cam)
    sc.collection.objects.link(eye)
    sc.camera = eye
    out = folder / ("xray" if xray else "frames")
    speed = clip.get("speed", 0.)
    several = clip.get("cameras", [])
    if xray:
        several = [c for c in several if c["name"] == clip["reference"]]
    if clip.get("cameras"):
        scenery.tripods(clip["cameras"])
    groups = {}                                                # cameras that start together see the same instants
    for c in several or [{"name": "", "delay": 0.}]:
        (out / c["name"]).mkdir(parents=True, exist_ok=True)
        groups.setdefault(c["delay"], []).append(c)

    def look_from(rotation, position, lens):
        """OpenCV camera (x right, y down, z ahead) to Blender (x right, y up, z behind)."""
        axes = B @ np.array(rotation).T @ np.diag([1., -1., -1.])
        eye.matrix_world = Matrix([[*axes[a], to_blender(position)[a]] for a in range(3)] + [[0, 0, 0, 1]])
        cam.lens = lens * zoom / quality["width"] * 36.
        scenery.clear_view(float(position[0]))
    for i in frames if frames is not None else range(clip["pictures"]):
        for delay, together in groups.items():
            at = i + delay * clip["fps"]                       # picture number on the common clock, not always whole
            now = {k: between(z[k], [at])[0] for k in ("vertices", "crank_angle", "pedal_pitch", "bike_lean", "held") if k in z}
            athlete.frame(now["vertices"].astype(float))
            if held:
                held.frame(now["held"].astype(float))
            travelled = speed * at / clip["fps"]
            if clothes:
                clothes.frame(z, at)
            if bones:
                bones.frame(i)
            if bike:
                bike.frame(float(now["crank_angle"]), {-1: float(now["pedal_pitch"][1]), 1: float(now["pedal_pitch"][0])}, travelled, float(now.get("bike_lean", 0.)))
            scenery.frame(travelled)
            for c in together:
                if several:
                    scenery.film_from(c["name"])
                    look_from(c["rotation"], c["position"], c["camera_matrix"][0][0])
                else:
                    look_from(clip["camera_path"]["rotation"][i], clip["camera_path"]["position"][i], clip["camera_matrix"][0][0])
                sc.render.filepath = str(out / c["name"] / f"{i:05d}.jpg")
                bpy.ops.render.render(write_still=True)
                print(f"frame {i}", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    chosen = [int(a) for a in args[args.index("--frames") + 1].split(",")] if "--frames" in args else None
    main(args[0], "--xray" in args, chosen)
