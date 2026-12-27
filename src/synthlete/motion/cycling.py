"""A cyclist, built from bike-fitting numbers. No video and no recorded pose is used.

The rider comes first: the saddle and the bar are placed so that this body reaches the requested angles, as a fitter
would do. Then the pedals turn, the feet follow them, the hands stay on the bar, and small natural variations are added.
"""
from __future__ import annotations

import numpy as np
import torch

from ..body.mhr import MHRBody, solve

BB_HEIGHT = .27                                   # bottom bracket above the ground, m
DEFAULTS = {
    "body": {"height": 1.75, "shape_spread": 1.0},
    "bike": {"crank_length": .1725, "knee_flexion_bottom": 32., "trunk_angle": 42., "elbow_flexion": 25., "arm_angle": 82.,
             "saddle_setback": .21, "hand_width": .40, "pedal_width": .125, "cleat_stack": .028, "toe_out": 5.},
    "motion": {"cadence": 88., "ankling": 12., "toe_down": 18., "knee_out": 0., "gaze": -20., "cycle_variability": 1.0, "duration": 8.},
    "camera": {"fps": 30},
}
SIDES = {"l": 1., "r": -1.}
_LEG = ("upleg_twist", "upleg_ry", "upleg_rz", "knee_bend", "lowleg_twist", "foot_bend", "foot_lean0")
_ARM = ("clavicle_ry", "clavicle_rz", "uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist", "wrist_ry", "wrist_rz")
_TRUNK = ("root_rx", "spine_bend0", "spine_bend1", "neck_bend", "head_bend")


def _smooth_noise(rng, n: int, fps: float, tau: float, dim: int = 1) -> np.ndarray:
    """Slow random drift with unit standard deviation."""
    m = int(6 * tau * fps) + 10
    k = np.exp(-.5 * (np.arange(-m, m + 1) / (tau * fps / 2)) ** 2)
    x = np.stack([np.convolve(rng.standard_normal(n + 2 * m), k, "valid") for _ in range(dim)], 1)
    return x / np.sqrt((k ** 2).sum())


def _bend(a, b, c) -> torch.Tensor:
    """0 when a, b, c are aligned, in degrees."""
    u, v = torch.nn.functional.normalize(b - a, dim=-1), torch.nn.functional.normalize(c - b, dim=-1)
    return torch.rad2deg(torch.acos((u * v).sum(-1).clamp(-.99999, .99999)))


def _pitch(v) -> torch.Tensor:
    return torch.rad2deg(torch.atan2(v[..., 1], v[..., 2]))


def _rx(a):
    c, s, o, z = torch.cos(a), torch.sin(a), torch.ones_like(a), torch.zeros_like(a)
    return torch.stack([o, z, z, z, c, -s, z, s, c], -1).reshape(*a.shape, 3, 3)


def _ry(a):
    c, s, o, z = torch.cos(a), torch.sin(a), torch.ones_like(a), torch.zeros_like(a)
    return torch.stack([c, z, s, z, o, z, -s, z, c], -1).reshape(*a.shape, 3, 3)


def settings(params: dict) -> dict:
    out = {}
    for group, values in DEFAULTS.items():
        out[group] = {**values, **{k: v for k, v in params.get(group, {}).items() if k in values}}
    return out


@torch.no_grad()
def ride(body: MHRBody, params: dict, seed: int = 0) -> dict:
    cfg = settings(params)
    bike, mo, fps = cfg["bike"], cfg["motion"], float(cfg["camera"]["fps"])
    rng = np.random.default_rng([seed, 1])
    T, J, dev = body.tensor, body.joint, body.device
    shape, identity = body.random_shape(np.random.default_rng([seed, 0]), cfg["body"]["shape_spread"])

    # the person standing: size, and the foot as a rigid block measured from the sole under the ball
    v0 = body.vertices(shape[None], identity)[0]
    s = cfg["body"]["height"] / float(v0[:, 1].max() - v0[:, 1].min())
    k0 = body.fk(shape[None])[0] * s
    sole = float(v0[:, 1].min()) * s
    foot_joints = {c: J(f"{c}_talocrural", f"{c}_subtalar", f"{c}_ball") for c in SIDES}
    foot = {}
    for c in SIDES:
        p = k0[foot_joints[c]]
        d = p[2] - p[1]
        p = (p - torch.stack([p[2, 0], T(sole), p[2, 2]])) @ _ry(-torch.atan2(d[0], d[2])).T
        foot[c] = p
    fk = lambda p: body.fk(p) * s
    hips, shoulders = J("l_upleg", "r_upleg"), J("l_uparm", "r_uparm")
    base = shape.clone()

    # ---- upper body, both sides together
    curl = [f"{c}_{f}{i}_rz" for c in SIDES for f in ("index", "middle", "ring", "pinky") for i in (1, 2, 3)]
    base[body.index(*curl)] = .75
    trunk_i, arm_i = body.index(*_TRUNK), {c: body.index(*[f"{c}_{a}" for a in _ARM]) for c in SIDES}
    start = T([np.radians(90 - bike["trunk_angle"]) * .55, .25, .25, -.1, -.1] + [0., 0., 0., 0., 0., .4, 0., 0., 0.])
    low = torch.cat([body.low[trunk_i], body.low[arm_i["l"]]]); high = torch.cat([body.high[trunk_i], body.high[arm_i["l"]]])
    eye = J("l_eye", "l_eye_null")
    arm = {c: J(f"{c}_uparm", f"{c}_lowarm", f"{c}_wrist", f"{c}_index1", f"{c}_pinky1") for c in SIDES}

    def with_upper(x):
        p = base[None].repeat(len(x), 1)
        p[:, trunk_i] = x[:, :5]
        for c in SIDES:
            p[:, arm_i[c]] = x[:, 5:]
        return p

    def upper(x, _):
        k = fk(with_upper(x))
        trunk = k[:, shoulders].mean(1) - k[:, hips].mean(1)
        S, E, W, I, P = (k[:, i] for i in arm["l"])
        reach = W - S
        gaze = k[:, eye[1]] - k[:, eye[0]]
        across = torch.nn.functional.normalize(I - P, dim=-1)
        along = torch.nn.functional.normalize(.5 * (I + P) - W, dim=-1)
        want = T([-.15, -.35, .93])
        return torch.stack([
            (_pitch(trunk) - bike["trunk_angle"]) * .2,
            (_bend(S, E, W) - bike["elbow_flexion"]) * .1,
            (_pitch(trunk) - _pitch(reach) - bike["arm_angle"]) * .1,
            (W[:, 0] - bike["hand_width"] / 2) * 25,
            (E[:, 0] - .5 * (S[:, 0] + W[:, 0]) - .02) * 12,
            torch.relu(E[:, 1] - .5 * (S[:, 1] + W[:, 1]) + .01) * 15,
            (_pitch(gaze) - mo["gaze"]) * .05,
            (1 - across[:, 1]) * 2, *((along - want).unbind(1)),
            *(((x - start) * T([.4, 1., 1., .8, .8, 1.5, 1.5, .3, .3, .1, .02, .15, .5, .5])).unbind(1))], 1)

    x = solve(upper, start[None], low, high, 60, max_step=.15)
    base = with_upper(x)[0]
    still = fk(base[None])[0]

    # ---- pedals
    n = int(round(mo["duration"] * fps))
    a = float(mo["cycle_variability"])
    noise = lambda tau, dim=1: a * _smooth_noise(rng, n, fps, tau, dim)
    speed = 6. * mo["cadence"] / fps * (1 + .03 * noise(1.2)[:, 0])
    theta = rng.uniform(0, 360) + np.concatenate([[0.], np.cumsum(speed)[:-1]])          # right crank, 0 = top
    crank = {"r": T(np.radians(theta)), "l": T(np.radians(theta + 180))}
    ankle_noise = {c: T(np.radians(3. * noise(.6)[:, 0])) for c in SIDES}
    knee_noise = {c: T(.007 * noise(.6)[:, 0]) for c in SIDES}

    def feet(c, t, extra):
        pitch = torch.deg2rad(mo["toe_down"] + mo["ankling"] * torch.cos(t - np.radians(280.))) + extra
        R = _rx(pitch) @ _ry(torch.full_like(pitch, SIDES[c] * np.radians(bike["toe_out"])))
        axle = torch.stack([torch.full_like(t, SIDES[c] * bike["pedal_width"]), BB_HEIGHT + bike["crank_length"] * torch.cos(t),
                            bike["crank_length"] * torch.sin(t)], -1)
        return (axle + R @ T([0, bike["cleat_stack"], 0]))[:, None] + torch.einsum("bij,kj->bki", R, foot[c])

    # ---- saddle height: the requested knee flexion with the right pedal at the bottom
    leg_i = {c: body.index(*[f"{c}_{q}" for q in _LEG]) for c in SIDES}
    leg_j = {c: J(f"{c}_upleg", f"{c}_lowleg", f"{c}_talocrural") for c in SIDES}
    rest = T([0., 0., -.9, 1.1, 0., 0., 0.])
    weight = T([.4, .4, .02, .02, .5, .05, .3])

    def pelvis_to(k, centre):
        return k + (centre - k[:, hips].mean(1))[:, None]

    def leg(c, target, base_rows, centre, knee_x):
        def f(q, rows):
            p = base_rows[rows].clone()
            p[:, leg_i[c]] = q[:, :7]
            mid = centre[rows].clone()
            if q.shape[1] == 8:
                mid[:, 1] = q[:, 7]
            k = pelvis_to(fk(p), mid)
            H, K, A = (k[:, i] for i in leg_j[c])
            r = [((k[:, foot_joints[c]] - target[rows]) * 25).flatten(1), (K[:, 0] - .5 * (H[:, 0] + A[:, 0]) - SIDES[c] * knee_x[rows])[:, None] * 6, (q[:, :7] - rest) * weight]
            if q.shape[1] == 8:
                r.append((_bend(H, K, A) - bike["knee_flexion_bottom"])[:, None] * .3)
            return torch.cat(r, 1)
        return f

    down = torch.full((1,), np.pi, device=dev)
    centre0 = T([[0., BB_HEIGHT + .70, -bike["saddle_setback"]]])
    one = leg("r", feet("r", down, 0 * down), base[None], centre0, T([mo["knee_out"]]))
    lo8, hi8 = torch.cat([body.low[leg_i["r"]], T([.6])]), torch.cat([body.high[leg_i["r"]], T([1.5])])
    x = solve(one, torch.cat([rest, centre0[0, 1:2]])[None], lo8, hi8, 60, max_step=.2)
    saddle_y = float(x[0, 7])

    # ---- every frame: the pelvis sways a little, the hands do not move
    sway = np.stack([.006 * np.sin(np.radians(theta) + .4), .003 * np.cos(2 * np.radians(theta)), .002 * np.sin(2 * np.radians(theta))], 1)
    centre = T(np.array([0., saddle_y, -bike["saddle_setback"]]) + sway + noise(1., 3) * [.004, .003, .006])
    P = base[None].repeat(n, 1)
    turn = np.stack([np.radians(1.0 * noise(1.)[:, 0]), np.radians(1.5 * np.cos(np.radians(theta)) + noise(.8)[:, 0]), np.radians(2. * np.sin(np.radians(theta) + .4) + noise(.8)[:, 0])], 1)
    P[:, body.index("root_rx", "root_ry", "root_rz")] += T(turn)
    for c in SIDES:
        f = leg(c, feet(c, crank[c], ankle_noise[c]), P, centre, mo["knee_out"] + knee_noise[c])
        P[:, leg_i[c]] = solve(f, rest[None].repeat(n, 1), body.low[leg_i[c]], body.high[leg_i[c]], 30)
    hand_j = {c: arm[c][2:] for c in SIDES}
    offset = T([0., saddle_y, -bike["saddle_setback"]]) - still[hips].mean(0)
    grip = {c: still[hand_j[c]] + offset for c in SIDES}
    head_i = body.index("spine_bend0", "spine_bend1", "spine_lean0", "spine_lean1", "spine_twist0", "spine_twist1")
    both = head_i + arm_i["l"] + arm_i["r"]
    chest = still[shoulders].mean(0) + offset
    chest_move = T(np.stack([-.006 * np.sin(np.radians(theta)), .003 * np.cos(2 * np.radians(theta) + .6), 0 * theta], 1) + noise(1., 3) * [.008, .006, .008])

    def arms(q, rows):
        p = P[rows].clone()
        p[:, both] = q
        k = pelvis_to(fk(p), centre[rows])
        r = [((k[:, hand_j[c]] - grip[c]) * 80).flatten(1) for c in SIDES]
        return torch.cat(r + [(k[:, shoulders].mean(1) - chest - chest_move[rows]) * 8, (q - base[both]) * .3], 1)

    P[:, both] = solve(arms, base[both][None].repeat(n, 1), body.low[both], body.high[both], 15, max_step=.1)

    k = fk(P)
    move = (centre - k[:, hips].mean(1))[:, None]
    k = k + move
    verts = body.vertices(P, identity) * s + move
    knee = {c: _bend(*(k[:, i] for i in leg_j[c])) for c in SIDES}
    bottom = torch.cos(crank["r"]).argmin()
    trunk = k[:, shoulders].mean(1) - k[:, hips].mean(1)
    checks = {
        "pedal_error_mm": max(float((k[:, foot_joints[c]] - feet(c, crank[c], ankle_noise[c])).norm(dim=-1).max()) for c in SIDES) * 1000,
        "hand_error_mm": max(float((k[:, hand_j[c]] - grip[c]).norm(dim=-1).max()) for c in SIDES) * 1000,
        "knee_flexion_bottom": float(knee["r"][bottom]), "knee_flexion_top": float(knee["r"].max()),
        "trunk_angle": float(_pitch(trunk).mean()), "elbow_flexion": float(_bend(*(k[:, i] for i in arm["l"][:3])).mean()),
        "largest_step_deg": float(torch.rad2deg((P[1:, 3:68] - P[:-1, 3:68]).abs().max())) * fps / 30.,
        "saddle_height": saddle_y - BB_HEIGHT, "height": float(cfg["body"]["height"]),
    }
    return {"vertices": verts.cpu().numpy(), "faces": body.faces, "joints": k.cpu().numpy(), "crank_angle": theta, "fps": fps,
            "hands": np.stack([(grip[c][0]).cpu().numpy() for c in ("l", "r")]), "saddle": np.array([0, saddle_y, -bike["saddle_setback"]]),
            "settings": cfg, "checks": checks}
