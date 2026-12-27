"""Loose clothes: a t-shirt and shorts cut from the body, wider than it, that hang, fold and swing.

The cloth is a net of points kept at their distances (extended position based dynamics), pulled by gravity and pushed out of the
body. It is worked out once for a clip, so every camera sees the same folds. The angles never depend on it.
"""
from __future__ import annotations

import numpy as np
import torch

SUBSTEPS, SETTLE = 14, 1.0            # steps between two pictures at 30 per second, seconds to hang before the clip starts


def _fields(rest: np.ndarray, j: dict, sleeve: float) -> dict[str, np.ndarray]:
    """Positive where each garment covers the standing body, about in metres."""
    along = lambda a, b: ((rest - a) @ (b - a)) / ((b - a) @ (b - a))
    gap = lambda a, b: np.linalg.norm(rest - (a + np.clip(along(a, b), 0, 1)[:, None] * (b - a)), axis=1)
    side = lambda f: np.where(rest[:, 0] > 0, f("l"), f("r"))
    hips, chest, neck = (j["l_upleg"] + j["r_upleg"]) / 2, (j["l_uparm"] + j["r_uparm"]) / 2, j["c_neck"]
    to_arm = np.min([np.minimum(gap(j[f"{s}_uparm"], j[f"{s}_lowarm"]), gap(j[f"{s}_lowarm"], j[f"{s}_wrist"] * 1.8 - j[f"{s}_lowarm"] * .8)) for s in "lr"], 0)
    to_leg = np.min([np.minimum(gap(j[f"{s}_upleg"], j[f"{s}_lowleg"]), gap(j[f"{s}_lowleg"], j[f"{s}_talocrural"])) for s in "lr"], 0)
    lower = side(lambda s: along(j[f"{s}_lowarm"], j[f"{s}_wrist"]))
    arm = (np.abs(rest[:, 0]) > abs(j["l_uparm"][0])) & (to_arm < to_leg) & (to_arm < gap(hips, chest)) & (to_arm < np.where(lower > 0, .15, .085))
    upper, thigh = side(lambda s: along(j[f"{s}_uparm"], j[f"{s}_lowarm"])), side(lambda s: along(j[f"{s}_upleg"], j[f"{s}_lowleg"]))
    cuff = (sleeve - upper) * .27 if sleeve <= 1 else (.93 - lower) * .25
    collar = neck[1] + .030 - .30 * (rest[:, 2] - neck[2]) - rest[:, 1]
    return {"shirt": np.where(arm, cuff, np.minimum(rest[:, 1] - hips[1] + .035, collar)),
            "shorts": np.where(arm, -1., np.minimum(hips[1] + .105 - rest[:, 1], (.66 - thigh) * .42))}


class Garment:
    """Part of the body surface with clean edges. Each point follows a place on an edge of the body mesh: a (1 - w) + b w."""

    def __init__(self, faces: np.ndarray, field: np.ndarray):
        field = field.copy()
        self_edge = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        partner, share = np.arange(len(field)), np.zeros(len(field))
        for a, b in (self_edge.T, self_edge.T[::-1]):          # points close to the border move onto it: no thin triangles
            t = field[a] / np.where(field[a] == field[b], 1., field[a] - field[b])
            near = (field[a] * field[b] < 0) & (t < .35)
            partner[a[near]], share[a[near]] = b[near], t[near]
        snapped = share > 0
        value = np.where(snapped, 0., field)
        keep = (value[faces] >= 0).all(1) & (value[faces] > 0).any(1)
        cut = ~keep & (value[faces] > 0).any(1)
        a, b, w, new, out = [*range(len(field))], [*partner], [*share], {}, [faces[keep]]

        def crossing(i, k):
            key = (min(i, k), max(i, k))
            if key not in new:
                new[key] = len(a)
                a.append(i), b.append(k), w.append(value[i] / (value[i] - value[k]))
            return new[key]
        extra = []
        for f in faces[cut]:
            ring = []
            for i, k in zip(f, np.roll(f, -1)):
                if value[i] >= 0:
                    ring.append(i)
                if value[i] * value[k] < 0:
                    ring.append(crossing(i, k))
            extra += [[ring[0], ring[m], ring[m + 1]] for m in range(1, len(ring) - 1)]
        full = np.concatenate([out[0], np.array(extra, int).reshape(-1, 3)])
        # the largest piece only
        label = np.arange(len(a))
        while True:
            low = label[full].min(1)
            before = label.copy()
            np.minimum.at(label, full.ravel(), np.repeat(low, 3))
            if (label == before).all():
                break
        names, count = np.unique(label[full[:, 0]], return_counts=True)
        full = full[label[full[:, 0]] == names[count.argmax()]]
        used, self.faces = np.unique(full, return_inverse=True)
        self.faces = self.faces.reshape(-1, 3)
        self.a, self.b, self.w = np.array(a)[used], np.array(b)[used], np.array(w, float)[used]
        self.edges, twice = np.unique(np.sort(np.concatenate([self.faces[:, [0, 1]], self.faces[:, [1, 2]], self.faces[:, [2, 0]]]), 1), axis=0, return_counts=True)
        self.border = np.unique(self.edges[twice == 1])

    def on(self, x):
        w = self.w[:, None] if isinstance(x, np.ndarray) else torch.as_tensor(self.w, dtype=x.dtype)[:, None]
        return x[self.a] * (1 - w) + x[self.b] * w


def _normals(x: torch.Tensor, faces: torch.Tensor) -> torch.Tensor:
    f = torch.linalg.cross(x[faces[:, 1]] - x[faces[:, 0]], x[faces[:, 2]] - x[faces[:, 0]])
    n = torch.zeros_like(x)
    for i in range(3):
        n.index_add_(0, faces[:, i], f)
    return torch.nn.functional.normalize(n, dim=1)


def poking(x: torch.Tensor, faces: torch.Tensor, under: torch.Tensor, normal: torch.Tensor):
    """For every point below a cloth: the triangle that covers it, and how far it comes out of it (negative = well inside)."""
    a, b, c = x[faces[:, 0]], x[faces[:, 1]], x[faces[:, 2]]
    n = torch.nn.functional.normalize(torch.linalg.cross(b - a, c - a), dim=1)
    t = torch.cdist(under, (a + b + c) / 3).topk(8, largest=False).indices
    p, u, w = under[:, None] - a[t], (b - a)[t], (c - a)[t]
    out = (p * n[t]).sum(2)
    uu, ww, uw, pu, pw = (u * u).sum(2), (w * w).sum(2), (u * w).sum(2), (p * u).sum(2), (p * w).sum(2)
    size = (uu * ww - uw * uw).clamp(min=1e-14)
    s, r = (ww * pu - uw * pw) / size, (uu * pw - uw * pu) / size
    covers = (s > -.05) & (r > -.05) & (s + r < 1.05) & ((n[t] * normal[:, None]).sum(2) > .2) & (out.abs() < .06)
    best = torch.where(covers, out.abs(), torch.full_like(out, 9.)).min(1)
    rows = torch.where(best.values < 9)[0]
    k = best.indices[rows]
    return rows, t[rows, k], out[rows, k]


def _tidy(x: torch.Tensor, faces: torch.Tensor, ring: torch.Tensor, count: torch.Tensor, layers: list) -> torch.Tensor:
    """Smooth the cloth of one picture, then push it out wherever something below comes through a triangle."""
    for _ in range(2):
        x = x + .5 * (torch.zeros_like(x).index_add_(0, ring[:, 0], x[ring[:, 1]]) / count - x)
    smooth = x
    for _ in range(5):
        for under, normal, gap in layers:
            _, t, out = poking(x, faces, under, normal)
            push = torch.where(out < .025, (out + gap).clamp(min=0), 0.)       # further out it belongs to another fold
            if not (push > 1e-4).any():
                continue
            lift = torch.zeros(len(x)).scatter_reduce(0, faces[t].ravel(), push.repeat_interleave(3), "amax")
            spread = torch.zeros(len(x)).index_add_(0, ring[:, 0], lift[ring[:, 1]]) / count[:, 0]
            x = x + _normals(x, faces) * torch.maximum(lift, .7 * spread)[:, None]
            moved = x - smooth                                 # never far, or a fold under the arm would jump
            x = smooth + moved * (.02 / moved.norm(dim=1, keepdim=True).clamp(min=.02))
    return x


@torch.no_grad()
def dress(clip: dict, sleeve: float = .60, ease: float = 1., seed: int = 0) -> dict[str, dict]:
    """T-shirt and shorts for a clip: faces, and points for every picture."""
    rest, faces = clip["rest"].astype(float), clip["faces"].astype(np.int64)
    joints = {n: clip["rest_joints"][i].astype(float) for i, n in enumerate(clip["joint_names"])}
    fields = _fields(rest, joints, sleeve)
    motion, fps = torch.as_tensor(clip["vertices"], dtype=torch.float32), float(clip["fps"])
    skin, rest_t = torch.as_tensor(faces), torch.as_tensor(rest, dtype=torch.float32)
    outward = _normals(rest_t, skin)
    hips, chest = joints["l_upleg"][1], joints["l_uparm"][1]
    out = {}
    for name in ("shorts", "shirt"):
        g = Garment(faces, fields[name])
        start, n0 = g.on(rest_t), torch.nn.functional.normalize(g.on(outward), dim=1)
        y = start[:, 1].numpy()
        inside = g.on(fields[name][:, None])[:, 0]             # how far from the border
        if name == "shirt":                                    # wide at the waist and the sleeves, close at the shoulders
            room = np.interp((y - hips) / (chest - hips), [0, .5, 1.], [.046, .038, .012]) + .012 * (np.abs(start[:, 0].numpy()) > abs(joints["l_uparm"][0])) * np.clip(1 - inside / .08, 0, 1)
        else:                                                  # an elastic waist, then wide legs
            room = np.interp(hips + .10 - y, [0, .03, .14, .32], [.004, .010, .026, .040])
        shape = start + n0 * torch.as_tensor(room * ease, dtype=torch.float32)[:, None]
        e = torch.as_tensor(g.edges)
        ring = torch.cat([e, e.flip(1)])
        count = torch.zeros(len(start)).index_add_(0, ring[:, 0], torch.ones(len(ring)))[:, None]
        for _ in range(14):                                    # cloth does not follow every hollow of the body
            mean = torch.zeros_like(shape).index_add_(0, ring[:, 0], shape[ring[:, 1]]) / count
            shape = shape + .5 * (mean - shape)
            short = (torch.as_tensor(room * ease * .6, dtype=torch.float32) - ((shape - start) * n0).sum(1)).clamp(min=0)
            shape = shape + n0 * short[:, None]
        # bending: the two points across each inner edge
        f = torch.as_tensor(g.faces)
        across = {}
        for t in g.faces:
            for k in range(3):
                across.setdefault((min(t[k], t[k - 1]), max(t[k], t[k - 1])), []).append(t[k - 2])
        bend = torch.as_tensor([v for v in across.values() if len(v) == 2])
        pairs = torch.cat([e, bend])
        length = (shape[pairs[:, 0]] - shape[pairs[:, 1]]).norm(dim=1)
        stiff = torch.cat([torch.full((len(e),), 1.), torch.full((len(bend),), .06)])
        ends = torch.cat([pairs[:, 0], pairs[:, 1]])
        weight = torch.zeros(len(start)).index_add_(0, ends, torch.cat([stiff, stiff]).clamp(min=.25))[:, None]
        # body points each cloth point may touch: close to it on the standing body, so that an arm never catches the side
        own = torch.as_tensor(np.random.default_rng(seed).permutation(np.where(fields[name] > -.14)[0])[:3600])
        solid, solid_faces, solid_rest = motion, skin, rest_t
        if "shorts" in out:                                    # the shirt also lies on the shorts
            under = out["shorts"]
            solid = torch.cat([motion, torch.as_tensor(under["points"])], 1)
            solid_faces = torch.cat([skin, torch.as_tensor(under["faces"]) + len(rest)])
            solid_rest = torch.cat([rest_t, under["shape"]])
        near = torch.cdist(start, rest_t[own]).topk(min(130, len(own)), largest=False).indices
        touching = [own[near]]
        if "shorts" in out:
            touching.append(len(rest) + torch.cdist(start, solid_rest[len(rest):]).topk(90, largest=False).indices)
        held = torch.as_tensor(np.where(inside < .012)[0] if name == "shorts" else np.arange(0))
        if name == "shorts":
            held = held[start[held, 1] > hips + .06]
        else:
            held = torch.as_tensor(np.where((inside < .006) & (y > chest))[0])     # the collar stays around the neck
        gap = .004 if name == "shorts" else .007
        steps = max(1, int(round(30. * SUBSTEPS / fps)))
        h = 1 / (fps * steps)

        def body(at):
            i = min(int(at), len(solid) - 1)
            u = at - i
            return solid[i] if u < 1e-6 or i + 1 >= len(solid) else solid[i] * (1 - u) + solid[i + 1] * u
        now = body(0.)
        x = g.on(now) + torch.nn.functional.normalize(g.on(_normals(now, solid_faces)), dim=1) * torch.as_tensor(room * ease * .7, dtype=torch.float32)[:, None]
        v, frames = torch.zeros_like(x), []
        rows = torch.arange(len(x))

        def step(x, v, now, before, normal, drag):
            v = (v + h * torch.tensor([0., -9.81, 0.])) * drag
            old, x = x, x + h * v
            for _ in range(2):
                d = x[pairs[:, 0]] - x[pairs[:, 1]]
                size = d.norm(dim=1).clamp(min=1e-6)
                push = (d / size[:, None]) * ((length - size) * .5 * stiff)[:, None]
                move = torch.zeros_like(x).index_add_(0, ends, torch.cat([push, -push]))
                x = x + 1.5 * move / weight
            for near in touching:                              # the skin, then the shorts for the shirt
                d = x[:, None] - now[near]
                k = (d * d).sum(2).argmin(1)
                b, n = near[rows, k], normal[near[rows, k]]
                away = (d[rows, k] * n).sum(1)
                depth = (gap - away).clamp(min=0, max=.05)
                if near is not touching[0]:                    # below the edge of the shorts there is nothing to touch
                    depth = depth * ((d[rows, k] - n * away[:, None]).norm(dim=1) < .02)
                x = x + n * depth[:, None]
                slide = (x - old) - (now[b] - before[b])       # cloth that touches the skin is dragged along
                slide = slide - n * (slide * n).sum(1, keepdim=True)
                x = x - slide * (.35 * (depth > 0))[:, None]
            if len(held):
                x[held] = x[held] + .6 * (g.on(now)[held] + g.on(normal)[held] * gap - x[held])
            return x, (x - old) / h
        normal = _normals(now, solid_faces)
        for _ in range(int(SETTLE / h)):
            x, v = step(x, v, now, now, normal, .97)
        frames.append(x.clone())
        drag = .985 ** (h * 420)
        for i in range(1, len(motion)):
            for k in range(steps):
                before, now = now, body(i - 1 + (k + 1) / steps)
                if k % 3 == 0:
                    normal = _normals(now, solid_faces)
                x, v = step(x, v, now, before, normal, drag)
            frames.append(x.clone())
        below = torch.as_tensor(np.where(fields[name] > -.02)[0])
        for i, x in enumerate(frames):
            layers = [(motion[i][below], _normals(motion[i], skin)[below], .005)]
            if "shorts" in out:
                lower = torch.as_tensor(out["shorts"]["points"][i])
                layers.append((lower, _normals(lower, torch.as_tensor(out["shorts"]["faces"])), .005))
            frames[i] = _tidy(x, f, ring, count, layers)
        out[name] = {"faces": g.faces, "points": torch.stack(frames).numpy(), "inside": inside, "shape": shape}
    return out
