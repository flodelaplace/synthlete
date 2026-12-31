"""Squats: two legs, arms overhead, barbell on the back, or one leg. No video and no recorded movement is used.

The feet are planted. The knee bends as deep as asked, the trunk leans as asked, and the body finds by itself where the hips
must go to keep its weight above the feet. The arms follow the kind of squat.
"""
from __future__ import annotations

import numpy as np
import torch

from ..body.mhr import MHRBody, solve
from .cycling import BACK, _LEG, SIDES, _bend, _pitch, _rx, _ry, _smooth_noise
from .defaults import SQUAT as DEFAULTS, SQUAT_KINDS

SHOE = .026                                       # thickness of the sole, m
# share of the body weight and place of the centre of mass along each segment (de Leva 1996, between men and women)
MASS = {"head": .068, "trunk": .430, "uparm": .0263, "lowarm": .015, "hand": .0058, "thigh": .1447, "shin": .0457, "foot": .0133}


def settings(params: dict) -> dict:
    kind = params.get("motion", {}).get("kind", DEFAULTS["motion"]["kind"])
    if kind not in SQUAT_KINDS:
        raise ValueError(f"motion.kind is one of {', '.join(SQUAT_KINDS)}, not {kind}")
    usual = {g: {**values, **(SQUAT_KINDS[kind] if g == "motion" else {})} for g, values in DEFAULTS.items()}
    return {g: {**values, **{k: v for k, v in params.get(g, {}).items() if k in values}} for g, values in usual.items()}


def cycle(params: dict) -> float:
    """Seconds from one squat to the next."""
    mo = settings(params)["motion"]
    return mo["down_time"] + mo["pause"] + mo["up_time"] + mo["rest"]


def _smooth(x):
    """From 0 to 1 with no jolt at either end."""
    x = np.clip(x, 0, 1)
    return x ** 3 * (10 - 15 * x + 6 * x * x)


@torch.no_grad()
def squat(body: MHRBody, params: dict, seed: int = 0) -> dict:
    cfg = settings(params)
    mo, fps = cfg["motion"], float(cfg["camera"]["fps"])
    kind, one_leg = mo["kind"], mo["kind"] == "single_leg"
    if mo["leg"] not in SIDES and mo["leg"] not in ("left", "right"):
        raise ValueError(f"motion.leg is left or right, not {mo['leg']}")
    if min(mo["down_time"], mo["up_time"]) < .3:
        raise ValueError("motion.down_time and motion.up_time must be at least 0.3 s")
    support = (mo["leg"][0],) if one_leg else tuple(SIDES)
    rng = np.random.default_rng([seed, 1])
    T, J = body.tensor, body.joint
    shape, identity = body.random_shape(np.random.default_rng([seed, 0]), cfg["body"]["shape_spread"], cfg["body"]["bmi"], cfg["body"]["figure"])
    v0 = body.vertices(shape[None], identity)[0]
    s = cfg["body"]["height"] / float(v0[:, 1].max() - v0[:, 1].min())
    k0, v0 = body.fk(shape[None])[0] * s, v0 * s
    sole = float(v0[:, 1].min())
    fk = lambda p: body.fk(p) * s
    hips, shoulders = J("l_upleg", "r_upleg"), J("l_uparm", "r_uparm")
    foot_j = {c: J(f"{c}_talocrural", f"{c}_subtalar", f"{c}_ball") for c in SIDES}
    leg_j = {c: J(f"{c}_upleg", f"{c}_lowleg", f"{c}_talocrural") for c in SIDES}
    arm = {c: J(f"{c}_uparm", f"{c}_lowarm", f"{c}_wrist", f"{c}_index1", f"{c}_pinky1") for c in SIDES}
    eye = J("l_eye", "l_eye_null")
    size = {c: [float((k0[b] - k0[a]).norm()) for a, b in zip(q, q[1:])] for c, q in ((c, leg_j[c]) for c in SIDES)}
    arm_size = {c: [float((k0[arm[c][i + 1]] - k0[arm[c][i]]).norm()) for i in (0, 1)] for c in SIDES}

    # ---- how deep, at each picture: 0 = standing, 1 = lowest point
    n = int(round(mo["duration"] * fps))
    t = np.arange(n) / fps
    vary, habit = float(mo["cycle_variability"]), np.random.default_rng([seed, 2]).standard_normal(6).clip(-2, 2) * mo["asymmetry"]
    chance = lambda: float(np.clip(rng.standard_normal(), -2, 2))
    w, events, start, rep = np.zeros(n), [], .25 * mo["rest"] + .15, 0
    deep = np.zeros(n)
    while start < t[-1] + .001 if n else False:
        down, stay, up, rest = (mo[q] * (1 + .06 * vary * chance()) for q in ("down_time", "pause", "up_time", "rest"))
        low, back = start + down, start + down + stay
        this = np.where(t < back, _smooth((t - start) / down), 1 - _smooth((t - back) / up))
        inside = (t >= start) & (t < back + up)
        w[inside] = this[inside]
        deep[t >= start] = mo["depth"] * (1 + .035 * vary * chance()) + mo["fatigue"] * -3. * rep
        name = {"l": "left", "r": "right"}[support[0]] if one_leg else "both"
        events += [(start, name, "start"), (.5 * (low + back), name, "lowest_point"), (back + up, name, "end")]
        start, rep = back + up + rest, rep + 1
    noise = lambda tau: vary * _smooth_noise(rng, n, fps, tau)[:, 0]
    knee_want = mo["standing_knee"] + (np.where(deep > 0, deep, mo["depth"]) - mo["standing_knee"]) * w
    lean_want = mo["standing_lean"] + (mo["trunk_lean"] - mo["standing_lean"]) * w ** 1.15 + .8 * noise(1.5)
    W = T(w)

    # ---- the feet do not move, except heels that rise if asked
    planted, middle, width = {}, {}, 0. if one_leg else mo["stance_width"]
    lift = np.radians(mo["heel_rise"]) * w ** 2
    for c in SIDES:
        p = k0[foot_j[c]]
        d = p[2] - p[1]
        flat = (p - torch.stack([p[2, 0], T(sole), p[2, 2]])) @ _ry(-torch.atan2(d[0], d[2])).T
        a = T(lift)
        out = torch.full_like(a, SIDES[c] * float(np.radians(mo["toe_out"] + 1.5 * habit[0] * SIDES[c])))
        R = _ry(out) @ _rx(a)
        toe = _ry(out[:1])[0] @ T([0., 0., 1.])                              # where the foot points
        ankle_back = -float(flat[0, 2])
        at = T([SIDES[c] * width / 2, SHOE, 0.]) + toe * ankle_back * .5
        planted[c] = at + torch.einsum("bij,kj->bki", R, flat)
        middle[c] = (at - toe * ankle_back * .42).cpu().numpy()              # middle of the foot, from the heel to the toes
    under = np.mean([middle[c] for c in support], 0)

    # ---- where the arms go
    front, o = np.radians(mo["arms_front"]), SIDES
    raised = _smooth(w * 1.6) if kind in ("two_legs", "single_leg") else np.ones(n)
    ahead = np.radians(12) + (front - np.radians(12)) * raised
    drop = np.radians(mo["arm_drop"]) * w + np.radians(1.5) * noise(1.2)

    def arm_ways(c, lean):
        """Directions of the upper arm and of the forearm for a trunk that leans forwards by `lean` radians."""
        if kind == "overhead":                                                # in line with the trunk, or falling forwards
            tip = lean * .75 + T(drop)
            wide = float(np.tan(np.radians(mo["arms_apart"])))
            up = torch.stack([torch.full_like(tip, o[c] * wide), torch.cos(tip), torch.sin(tip)], 1)
            fore = torch.stack([torch.full_like(tip, o[c] * wide * .8), torch.cos(tip), torch.sin(tip) - .02], 1)
        elif kind == "barbell":                                               # elbows down and back, hands on the bar
            up = torch.stack([torch.full_like(lean, o[c] * .60), torch.full_like(lean, -.80), -.15 - .4 * torch.sin(lean)], 1)
            fore = torch.stack([torch.full_like(lean, o[c] * .30), torch.full_like(lean, .95), .10 + 0 * lean], 1)
        else:
            a = T(ahead)
            up = torch.stack([torch.full_like(a, o[c] * .10), -torch.cos(a), torch.sin(a)], 1)
            fore = torch.stack([torch.full_like(a, -o[c] * .10), -torch.cos(a + .12), torch.sin(a + .12)], 1)
        return [torch.nn.functional.normalize(x, dim=1) for x in (up, fore)]

    # ---- legs, pelvis and back together, with the weight above the feet
    lower = body.index("root_rx", "root_ry", "root_rz", "spine_bend0", "spine_bend1", "spine_lean0", "spine_lean1") + [i for c in SIDES for i in body.index(*[f"{c}_{q}" for q in _LEG])]
    P = shape[None].repeat(n, 1)
    guess = P[:, lower].clone()
    bend = T(np.radians(knee_want))
    for i in (0, 1):
        guess[:, 7 + 7 * i + 2], guess[:, 7 + 7 * i + 3] = -.85 * bend, bend
    # the lean of the trunk is shared: the lower back rounds, mostly in the second half of the way down, and the pelvis does the rest
    upright = 90 - float(_pitch((k0[shoulders].mean(0) - k0[hips].mean(0))[None])[0])
    rounding = mo["back_rounding"] * w ** 1.5
    guess[:, 0] += T(np.radians(lean_want - upright - BACK * rounding))
    guess[:, 3:5] += T(np.radians(rounding))[:, None] / 2
    lean_t, knee_t, shift = T(lean_want), T(knee_want), T(mo["hip_shift"] * w + .004 * noise(1.5) + .004 * habit[1] * w)
    knees = {c: T(mo["knees_in"] * w * (1 + .2 * o[c] * habit[2]) + .004 * noise(.7)) for c in SIDES}
    out_t = {c: float(np.tan(np.radians(mo["toe_out"]))) for c in SIDES}
    ways = {c: arm_ways(c, torch.deg2rad(lean_t)) for c in SIDES}
    free = None if not one_leg else "r" if support[0] == "l" else "l"
    if free:                                                                  # the other leg is held in the air
        behind = mo["free_leg"] == "behind"
        thigh = np.radians(-2. if behind else 26.) + np.radians(-6. if behind else 48.) * w
        fold = np.radians(46. if behind else 44.) + np.radians(44. if behind else -24.) * w
        away = [T(np.stack([0 * w + o[free] * .03, -np.cos(a), np.sin(a)], 1)) for a in (thigh, thigh - fold)]
    drop_hip = T(np.sin(np.radians(mo["pelvic_drop"])) * w)

    def place(k, rows):
        """The support feet decide where the body is."""
        gap = torch.stack([(planted[c][rows] - k[:, foot_j[c]]).mean(1) for c in support]).mean(0)
        return k + gap[:, None]

    def weight(k, rows):
        """Centre of mass, with the arms where they are going to be."""
        H, S = k[:, hips].mean(1), k[:, shoulders].mean(1)
        total = MASS["trunk"] * (H + .56 * (S - H)) + MASS["head"] * (S + 1.28 * (k[:, eye[0]] - S) * T([1., 1., .4]))
        for c in SIDES:
            h, q, a = (k[:, i] for i in leg_j[c])
            total = total + MASS["thigh"] * (h + .39 * (q - h)) + MASS["shin"] * (q + .44 * (a - q)) + MASS["foot"] * k[:, foot_j[c]].mean(1)
            sh = k[:, arm[c][0]]
            el = sh + arm_size[c][0] * ways[c][0][rows]
            total = total + MASS["uparm"] * .5 * (sh + el) + (MASS["lowarm"] + 2.4 * MASS["hand"]) * (el + .46 * arm_size[c][1] * ways[c][1][rows])
        share, bar = 2 * sum(MASS[x] for x in ("thigh", "shin", "foot", "uparm")) + 2 * (MASS["lowarm"] + 2.4 * MASS["hand"]) + MASS["trunk"] + MASS["head"], 0.
        if kind == "barbell":
            bar = mo["load"] / (cfg["body"]["bmi"] * cfg["body"]["height"] ** 2)
            total = total + bar * (S + _behind(k))
        return total / (share + bar)

    def _behind(k):
        """From the middle of the shoulders to the bar: on the upper back."""
        up = torch.nn.functional.normalize(k[:, shoulders].mean(1) - k[:, hips].mean(1), dim=1)
        back = torch.stack([0 * up[:, 0], up[:, 2], -up[:, 1]], 1)
        return .050 * up + .105 * back

    def f(x, rows):
        p = P[rows].clone()
        p[:, lower] = x
        k = place(fk(p), rows)
        com = weight(k, rows)
        trunk = k[:, shoulders].mean(1) - k[:, hips].mean(1)
        r = [((k[:, foot_j[c]] - planted[c][rows]) * 45).flatten(1) for c in support]
        flex = torch.stack([_bend(*(k[:, i] for i in leg_j[c])) for c in support]).mean(0)
        middle_x = T(float(under[0])) + shift[rows]
        r += [((flex - knee_t[rows]) * .12)[:, None], ((90 - _pitch(trunk) - lean_t[rows]) * .12)[:, None], ((com[:, 2] - float(under[2]) - mo["balance"]) * 25)[:, None],
              ((com[:, 0] - middle_x) * 25)[:, None], ((k[:, hips[0], 2] - k[:, hips[1], 2]) * 12)[:, None], (trunk[:, 0] * 8)[:, None]]
        level = k[:, hips[0], 1] - k[:, hips[1], 1]
        r += [((level - (0. if not free else o[support[0]] * float((k0[hips[0]] - k0[hips[1]]).norm()) * drop_hip[rows])) * 12)[:, None]]
        for c in support:
            h, q, a = (k[:, i] for i in leg_j[c])
            line = .5 * (h + a)
            r += [((q[:, 0] - line[:, 0] - o[c] * out_t[c] * (q[:, 2] - line[:, 2]) + o[c] * knees[c][rows]) * 8)[:, None]]
        if free:
            h, q, a = (k[:, i] for i in leg_j[free])
            r += [(q - h - size[free][0] * away[0][rows]) * 14, (a - q - size[free][1] * away[1][rows]) * 14]
        return torch.cat(r + [(x - guess[rows]) * T([5., .3, .3, .3, .3, 1., 1.] + [.25, .25, .02, .02, .4, .05, .3] * 2)], 1)

    P[:, lower] = solve(f, guess, body.low[lower], body.high[lower], 40)
    solved = place(fk(P), torch.arange(n))
    off = (weight(solved, torch.arange(n)) - T(under + [0, 0, mo["balance"]]) - torch.stack([shift, 0 * shift, 0 * shift], 1))[:, [0, 2]].norm(dim=1)

    # ---- head and arms
    grips = kind in ("overhead", "barbell")
    P[:, body.index(*[f"{c}_{x}{i}_rz" for c in SIDES for x in ("index", "middle", "ring", "pinky") for i in (1, 2, 3)])] = .95 if grips else .25
    names = ("clavicle_ry", "clavicle_rz", "uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist", "wrist_ry", "wrist_rz")
    upper = body.index("neck_bend", "head_bend") + body.index(*[f"{c}_{a}" for c in SIDES for a in names])
    first = P[:, upper].clone()
    S, up = solved[:, shoulders].mean(1), None
    lean_now = torch.deg2rad(90 - _pitch(S - solved[:, hips].mean(1)))
    ways = {c: arm_ways(c, lean_now) for c in SIDES}
    bar = S + _behind(solved) if kind == "barbell" else None
    calm = T([.5, .5] + [2., 2., .25, .1, .1, .05, .3, .8, .8] * 2)
    if kind == "overhead":
        calm[[2, 3, 11, 12]] = .5                                             # the collar bones go up with the arms

    def g(x, rows):
        p = P[rows].clone()
        p[:, upper] = x
        k = place(fk(p), rows)
        r = []
        for c in SIDES:
            A, E, H, I, L = (k[:, i] for i in arm[c])
            thumb = torch.nn.functional.normalize(I - L, dim=-1)
            if kind == "barbell":
                hold = bar[rows] + T([o[c] * mo["grip_width"] / 2, 0., 0.])
                palm = .5 * (.5 * (I + L) + H)
                r += [(palm - hold) * 30, (torch.nn.functional.normalize(E - A, dim=1) - ways[c][0][rows]) * 1.2, (1 - thumb[:, 0:1] * -o[c]) * .5]
            else:
                r += [(E - A - arm_size[c][0] * ways[c][0][rows]) * 14, (H - E - arm_size[c][1] * ways[c][1][rows]) * 14]
                r += [(1 - thumb[:, 0:1] * -o[c]) * .5 if kind == "overhead" else (1 - thumb[:, 1:2]) * .5]
        gaze = k[:, eye[1]] - k[:, eye[0]]
        return torch.cat(r + [((_pitch(gaze) - mo["gaze"] * (.3 + .7 * W[rows])) * .05)[:, None], (x - first[rows]) * calm], 1)
    P[:, upper] = solve(g, first, body.low[upper], body.high[upper], 40, max_step=.2)
    ball = body.index("l_ball_bend", "r_ball_bend")
    trial = shape[None].repeat(2, 1)
    trial[1, ball[0]] += .2
    v = body.vertices(trial, identity)
    tips = torch.argmax(v[0, :, 2] * (v[0, :, 1] < v[0, :, 1].min() + .03) * (v[0, :, 0] > 0))
    for c, i in zip("lr", ball):
        P[:, i] += float(torch.sign(v[1, tips, 1] - v[0, tips, 1])) * T(lift) * (c in support)

    k = fk(P)
    rows = torch.arange(n)
    move = (place(k, rows) - k)[:, :1]
    k = k + move
    verts = body.vertices(P, identity) * s + move
    knee = {c: _bend(*(k[:, i] for i in leg_j[c])).cpu().numpy() for c in SIDES}
    error = max(float((k[:, foot_j[c]] - planted[c]).norm(dim=-1).max()) for c in support) * 1000
    trunk = 90 - _pitch(k[:, shoulders].mean(1) - k[:, hips].mean(1)).cpu().numpy()
    lowest = int(np.argmax(w)) if n else 0
    thigh = {c: 90 - np.degrees(np.arctan2((k[:, leg_j[c][0], 1] - k[:, leg_j[c][1], 1]).cpu().numpy(), (k[:, leg_j[c][1]] - k[:, leg_j[c][0]])[:, [0, 2]].norm(dim=1).cpu().numpy())) for c in SIDES}
    checks = {"foot_error_mm": error, "balance_error_mm": float(off.max()) * 1000, "knee_flexion_max": float(np.mean([knee[c][lowest] for c in support])), "trunk_lean_max": float(trunk[lowest]),
              "thigh_from_vertical": float(np.mean([thigh[c][lowest] for c in support])), "squats": rep, "kind": kind,
              "lowest_skin_mm": float(verts[:, :, 1].min()) * 1000, "largest_step_deg": float(torch.rad2deg((P[1:, 3:68] - P[:-1, 3:68]).abs().max())) * fps / 60. if n > 1 else 0.,
              "bmi": body.bmi(shape[None], identity), "height": float(cfg["body"]["height"])}
    hands = np.stack([(.5 * (.5 * (k[:, arm[c][3]] + k[:, arm[c][4]]) + k[:, arm[c][2]])).cpu().numpy() for c in ("l", "r")], 1)
    if kind == "barbell":
        checks["hand_error_mm"] = float(np.abs(hands[:, :, 1:] - bar[:, None, 1:].cpu().numpy()).max()) * 1000
    checks["valid"] = bool(error < 8 and checks["balance_error_mm"] < 25 and checks["knee_flexion_max"] > .88 * deep.max() and checks.get("hand_error_mm", 0) < 25)
    rest_move = T([0., -sole, 0.])
    truth = {"landmarks": {name: (x * s + move[:, 0]).cpu().numpy() for name, x in body.bone_landmarks(P, shape, identity).items()},
             "standing": {name: (x[0] * s + rest_move).cpu().numpy() for name, x in body.bone_landmarks(shape[None], shape, identity).items()},
             "axes": {name: x.cpu().numpy() for name, x in body.hinge_axes(shape).items()}}
    held = {"held": hands} if kind == "overhead" and mo["stick"] else {"held": np.repeat(bar.cpu().numpy()[:, None], 2, 1) + np.array([[.01, 0, 0], [-.01, 0, 0]])} if kind == "barbell" else {}
    toes = np.stack([lift * (c in support) for c in "lr"], 1)
    return {"truth": truth, "rest": (v0 + rest_move).cpu().numpy(), "rest_joints": (k0 + rest_move).cpu().numpy(), "joint_names": body.joints, "sport": "squat", **held,
            "vertices": verts.cpu().numpy(), "faces": body.faces, "joints": k.cpu().numpy(), "fps": fps, "speed": 0., "settings": cfg, "checks": checks, "toes": toes,
            "events": [e for e in events if 0 <= e[0] <= t[-1]], "stance": np.stack([np.full(n, float(c in support)) for c in "lr"], 1)}
