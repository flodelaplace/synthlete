"""A runner, built from speed, cadence and running form. No video and no recorded movement is used.

Each foot is planted: during stance it does not slide on the ground, it lands on the heel, the middle or the front, then rolls
over the toes. The rise of the body follows gravity. Between two contacts, thigh, knee and ankle swing through curves whose
size depends on the speed. The pelvis turns and drops, the chest turns the other way, the arms balance the legs.

The runner stays around the origin and the ground moves backwards at the running speed, as on a treadmill.
"""
from __future__ import annotations

import numpy as np
import torch

from ..body.mhr import MHRBody, solve
from .defaults import RUNNING as DEFAULTS
from .cycling import _LEG, SIDES, _bend, _pitch, _rx, _ry, _smooth_noise

SHOE = .026                                       # thickness of the sole, m
TOES = .068                                       # from under the ball of the foot to where the shoe leaves the ground, m


def settings(params: dict) -> dict:
    return {g: {**values, **{k: v for k, v in params.get(g, {}).items() if k in values}} for g, values in DEFAULTS.items()}


def usual_contact(speed: float, height: float = 1.75) -> float:
    """Contact time in seconds, shorter when running faster and for short legs."""
    return .248 * (3.3 / speed) ** .62 * min(height / 1.75, 1.)


def _swing(u: np.ndarray, knots, values, slopes) -> np.ndarray:
    """Smooth curve through values with the given slopes at both ends and flat tops in between."""
    knots, values, slopes = (np.asarray(a, float) for a in (knots, values, slopes))
    i = np.clip(np.searchsorted(knots, u, "right") - 1, 0, len(knots) - 2)
    h = knots[i + 1] - knots[i]
    s = (u - knots[i]) / h
    return ((2 * s ** 3 - 3 * s ** 2 + 1) * values[i] + (s ** 3 - 2 * s ** 2 + s) * h * slopes[i]
            + (3 * s ** 2 - 2 * s ** 3) * values[i + 1] + (s ** 3 - s ** 2) * h * slopes[i + 1])


def vertical(phase, step: float, contact: float):
    """Height of the body during a step, metres, mean 0. phase: 0 = middle of the contact, 2 pi = one step later.

    Free fall in the air. On the ground the push rises and falls like half a sine and carries the weight over the whole step.
    """
    g, half = 9.81, contact / 2
    push = g * step * contact / (2 * np.pi)

    def height(at):
        s = np.abs((np.asarray(at) / (2 * np.pi) + .5) % 1 - .5) * step                    # time from the middle of the contact
        ground = -g * s ** 2 / 2 + push * (1 - np.cos(np.pi * np.minimum(s, half) / contact))
        speed = -g * half + push * np.pi / contact                                         # upwards, when the foot leaves
        edge, fly = -g * half ** 2 / 2 + push, s - half
        return np.where(s <= half, ground, edge + speed * fly - g * fly ** 2 / 2)
    return height(phase) - height(np.linspace(0, 2 * np.pi, 400, endpoint=False)).mean()


def _ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


class _Leg:
    """Side view of one leg: thigh and shin lengths, and the foot as a rigid block with flexible toes."""

    def __init__(self, thigh, shin, ankle_up, ankle_back, heel, strike):
        self.thigh, self.shin, self.up, self.back, self.heel, self.strike = thigh, shin, ankle_up, ankle_back, heel, strike

    def pitch(self, u, off, much=1.):
        """Foot pitch during stance, radians, positive = toes down. u: 0 = landing, 1 = leaving the ground."""
        land = np.radians({"rearfoot": -17., "midfoot": 1., "forefoot": 9.}[self.strike] * much)
        return land * (1 - _ease(u / .20)) + off * np.clip((u - .42) / .58, 0, None) ** 1.7

    def planted(self, pitch):
        """Height and forward position of the point under the ball of the foot, from its place when flat, and toe bend."""
        toes = np.minimum(np.clip(pitch, 0, None), np.radians(26) * np.tanh(np.clip(pitch, 0, None) / np.radians(26)) + 0 * pitch)
        lift = np.clip(pitch, 0, None) - toes
        y = TOES * np.sin(lift) + SHOE * np.cos(pitch)
        z = TOES * (1 - np.cos(lift)) + SHOE * np.sin(pitch)
        down = pitch < 0                                       # on the heel
        y = np.where(down, self.heel * np.sin(-pitch) + SHOE * np.cos(pitch), y)
        z = np.where(down, -self.heel + self.heel * np.cos(pitch) + SHOE * np.sin(pitch), z)
        return y, z, toes

    def ankle(self, y, z, pitch):
        """Ankle from the point under the ball."""
        c, s = np.cos(pitch), np.sin(pitch)
        return y + self.up * c + self.back * s, z + self.up * s - self.back * c

    def bend(self, dy, dz):
        """Thigh angle (forwards positive) and knee flexion that bring the ankle at (dy, dz) from the hip."""
        d = np.sqrt(dy ** 2 + dz ** 2)
        reach = np.clip(d, None, .9985 * (self.thigh + self.shin))
        knee = np.pi - np.arccos(np.clip((self.thigh ** 2 + self.shin ** 2 - reach ** 2) / (2 * self.thigh * self.shin), -1, 1))
        inner = np.arccos(np.clip((self.thigh ** 2 + reach ** 2 - self.shin ** 2) / (2 * self.thigh * reach), -1, 1))
        return np.arctan2(dz, -dy) + inner, knee, d / (self.thigh + self.shin)

    def reach(self, thigh, knee):
        shin = thigh - knee
        return -self.thigh * np.cos(thigh) - self.shin * np.cos(shin), self.thigh * np.sin(thigh) + self.shin * np.sin(shin)


@torch.no_grad()
def run(body: MHRBody, params: dict, seed: int = 0) -> dict:
    cfg = settings(params)
    mo, fps = cfg["motion"], float(cfg["camera"]["fps"])
    if mo["foot_strike"] not in ("rearfoot", "midfoot", "forefoot"):
        raise ValueError(f"motion.foot_strike is rearfoot, midfoot or forefoot, not {mo['foot_strike']}")
    if not 1.8 <= mo["speed"] <= 9:
        raise ValueError("motion.speed must be between 1.8 and 9 m/s")
    rng = np.random.default_rng([seed, 1])
    T, J = body.tensor, body.joint
    shape, identity = body.random_shape(np.random.default_rng([seed, 0]), cfg["body"]["shape_spread"], cfg["body"]["bmi"], cfg["body"]["figure"])
    v0 = body.vertices(shape[None], identity)[0]
    s = cfg["body"]["height"] / float(v0[:, 1].max() - v0[:, 1].min())
    k0, v0 = body.fk(shape[None])[0] * s, v0 * s
    sole = float(v0[:, 1].min())
    fk = lambda p: body.fk(p) * s
    hips, shoulders = J("l_upleg", "r_upleg"), J("l_uparm", "r_uparm")

    # ---- the foot as a block, seen from the point of the sole under the ball
    foot_joints = {c: J(f"{c}_talocrural", f"{c}_subtalar", f"{c}_ball") for c in SIDES}
    leg_j = {c: J(f"{c}_upleg", f"{c}_lowleg", f"{c}_talocrural") for c in SIDES}
    foot, legs = {}, {}
    for c in SIDES:
        p = k0[foot_joints[c]]
        d = p[2] - p[1]
        turn = _ry(-torch.atan2(d[0], d[2])).T
        under = torch.stack([p[2, 0], T(sole), p[2, 2]])
        foot[c] = (p - under) @ turn
        near = v0[(v0[:, 1] < sole + .02) & (torch.sign(v0[:, 0]) == SIDES[c])]
        heel = -float(((near - under) @ turn)[:, 2].min())
        h, k, a = (k0[i] for i in leg_j[c])
        legs[c] = _Leg(float((k - h).norm()), float((a - k).norm()), float(foot[c][0, 1]), -float(foot[c][0, 2]), heel, mo["foot_strike"])

    # ---- how wide the legs of this body are, inwards from their axis: they pass each other without touching
    skin, bone = v0[v0[:, 0] > 0].cpu().numpy(), k0[leg_j["l"]].cpu().numpy()
    axis = lambda y: np.interp(y, bone[::-1, 1], bone[::-1, 0])

    def inner(low, high):
        part = skin[(skin[:, 1] > low) & (skin[:, 1] < high) & (abs(skin[:, 0] - axis(skin[:, 1])) < .12)]
        return float((axis(part[:, 1]) - part[:, 0]).max())
    knee_y, ankle_y = bone[1, 1], bone[2, 1]
    apart_knees = 2 * inner(knee_y - .05, knee_y + .08) + .020
    apart_feet = inner(ankle_y + .08, knee_y - .05) + inner(sole, ankle_y) + .022
    apart_feet += .26 * np.sin(np.radians(max(mo["toe_out"], 0)))                          # toes outwards bring the ankles closer

    # ---- when each foot lands and leaves
    speed, n = float(mo["speed"]), int(round(mo["duration"] * fps))
    t = np.arange(n) / fps
    vary, habit = float(mo["cycle_variability"]), np.random.default_rng([seed, 2]).standard_normal(8).clip(-2, 2) * mo["asymmetry"]
    step = 60. / mo["cadence"]
    push = float(mo["push_off"]) - 1
    tall = cfg["body"]["height"]
    contact = min(usual_contact(speed, tall) * mo["contact_time"] * (1 + .25 * push) * (1 - .45 * (mo["bounce"] - 1)), .92 * step)
    # the body does not travel further over one foot than its legs allow without a deep bend of the knee
    contact = min(contact, float(np.interp(speed, [3, 5.5], [.90, 1.])) * .53 * tall / speed)
    count = int(t[-1] / step) + 9 if n else 9
    land = np.cumsum(step * (1 + .010 * vary * rng.standard_normal(count).clip(-2, 2))) - 4 * step - rng.uniform(0, 2 * step)
    order = [("l", "r")[i % 2] for i in range(count)]
    side = {c: SIDES[c] for c in SIDES}
    stay = np.array([contact * (1 + .012 * side[c] * habit[0] + .012 * vary * rng.standard_normal()) for c in order])

    # ---- the body rises between two contacts and sinks in the middle of each: once per step
    middle = land + stay / 2
    phase = 2 * np.pi * np.interp(t, middle, np.arange(count))                             # 0 = middle of a stance
    both_mid = lambda at: 2 * np.pi * np.interp(at, middle, np.arange(count))
    more = 1 + .35 * (mo["bounce"] - 1)                        # the hips of a bouncy runner move more than the rest of the body
    lift = lambda at: more * vertical(both_mid(at), step, contact)
    rise = float(np.ptp(more * vertical(np.linspace(0, 2 * np.pi, 200), step, contact)))
    stride = lambda at: np.pi * np.interp(at, middle, np.arange(count)) + (0 if order[0] == "l" else np.pi)    # 0 = middle of left stance, pi = right
    drift = _smooth_noise(rng, n, fps, 2.5, 3) * [.012, 0, .018] * vary
    turns = {"tilt": np.radians(mo["pelvis_tilt_range"] / 2), "yaw": np.radians(mo["pelvis_rotation"] * (1 + .4 * push)), "drop": np.radians(mo["pelvic_drop"]) / 1.3}

    def pelvis(at):
        """Height above its mean, sideways shift, and rotation (pitch, yaw, roll) of the pelvis at any instant."""
        q = stride(at)
        return lift(at), mo["pelvis_sway"] * np.cos(q - .2), np.stack([.35 * np.radians(mo["trunk_lean"]) + np.radians(3) + turns["tilt"] * np.cos(2 * q - 2.4),
                                                               turns["yaw"] * (np.cos(q - .14) + .27 * np.cos(3 * q + 1.94)),
                                                               turns["drop"] * (np.cos(q + 1.13) + .68 * np.cos(3 * q + .61))], -1)

    root = body.index("root_rx", "root_ry", "root_rz")
    twist = body.index("spine_twist0", "spine_twist1")
    lean = body.index("spine_lean0", "spine_lean1")
    probe = shape[None].repeat(4, 1)                           # which way each number turns the body
    for i, r in enumerate(root):
        probe[i + 1, r] += .1
    kp = fk(probe)
    across, spine = kp[:, hips[0]] - kp[:, hips[1]], kp[:, shoulders].mean(1) - kp[:, hips].mean(1)
    sign = T([float(torch.sign(spine[1, 2] - spine[0, 2])), -float(torch.sign(across[2, 2] - across[0, 2])), float(torch.sign(across[3, 1] - across[0, 1]))])
    # yaw > 0: the left hip goes back. roll > 0: the left hip goes up

    def hips_at(at, height):
        """Both hip joints (instants, 2, 3) and the rotation parameters of the pelvis."""
        up, shift, rot = pelvis(at)
        p = shape[None].repeat(len(at), 1)
        p[:, root] += T(rot) * sign
        k = fk(p)[:, hips]
        k = k - k.mean(1, keepdim=True)
        centre = np.stack([shift + np.interp(at, t, drift[:, 0]), height + up, np.interp(at, t, drift[:, 2])], 1)
        return k.cpu().numpy().astype(float) + centre[:, None], rot, centre

    ahead = .36 * speed * contact
    leave = np.radians(np.interp(speed, [2, 3.3, 6], [50, 55, 62]) + 16 * push)

    def stance_side(c, at, k):
        """Foot of leg c during its contact number k: pitch, point under the ball (y, z), toe bend."""
        u = (at - land[k]) / stay[k]
        pitch = legs[c].pitch(u, leave * (1 + .03 * side[c] * habit[1]), 1 + .12 * habit[7] + .05 * side[c] * habit[0])
        y, z, toes = legs[c].planted(pitch)
        start = ahead + np.interp(land[k], t, drift[:, 2]) - speed * (at - land[k])
        return pitch, y, z + start + legs[c].back, toes

    # height of the pelvis: the knee bends as asked during stance. The foot lands where the leg is as long at landing as when
    # it leaves the ground, and the pelvis comes down if a leg would have to be longer than it is
    height, grid = .53 * cfg["body"]["height"], np.linspace(0, 1, 25)
    inner = [k for k in range(2, count - 2)][:4]
    for turn in range(60):
        flex, far, ends = [], [], []
        for k in inner:
            c = order[k]
            at = land[k] + grid * stay[k]
            H = hips_at(at, height)[0][:, "lr".index(c)]
            pitch, y, z, _ = stance_side(c, at, k)
            ay, az = legs[c].ankle(y, z, pitch)
            _, knee, share = legs[c].bend(ay - H[:, 1], az - H[:, 2])
            flex.append(np.degrees(knee[3:20].max()))
            far.append(share.max())
            ends.append((share[0], share[-1]))
        gap, (first, last) = mo["stance_knee"] - np.mean(flex), np.mean(ends, 0)
        too_long = max(far) - .992
        if turn < 40:
            ahead += float(np.clip(.25 * (last - first), -.02, .02))
        elif turn == 40:
            ahead += mo["overstride"] - .05 * push
        height -= max(float(np.clip(gap / 420., -.03, .03)), .6 * too_long)
        if turn > 45 and (abs(gap) < .1 or abs(too_long) < 1e-3):
            break

    # ---- both legs, side view
    lift_knee = np.radians(np.clip((84 + 10.5 * (speed - 2)) * mo["heel_kick"], 55, 138))
    lift_thigh = np.radians(np.clip((27 + 7.5 * (speed - 2)) * mo["knee_lift"], 15, 80))
    H, rot, centre = hips_at(t, height)
    target = {c: np.zeros((n, 3)) for c in SIDES}              # point under the ball
    pitch, toes, stance = ({c: np.zeros(n) for c in SIDES} for _ in range(3))
    width = {c: side[c] * mo["step_width"] / 2 + .004 * habit[2] for c in SIDES}
    for c in SIDES:
        mine, i = [k for k in range(count) if order[k] == c], "lr".index(c)
        for k, after in zip(mine, mine[1:]):
            on = (t >= land[k]) & (t < land[k] + stay[k])
            if on.any():
                pitch[c][on], target[c][on, 1], target[c][on, 2], toes[c][on] = stance_side(c, t[on], k)
                stance[c][on] = 1
            t0, t1 = land[k] + stay[k], land[after]
            fly = (t >= t0) & (t < t1)
            if not fly.any():
                continue
            e, edge = 1e-3, []
            for at, which in ((np.array([t0 - e, t0]), k), (np.array([t1, t1 + e]), after)):
                p, y, z, bent = stance_side(c, at, which)
                ay, az = legs[c].ankle(y, z, p)
                hip = hips_at(at, height)[0][:, i]
                thigh, knee, _ = legs[c].bend(ay - hip[:, 1], az - hip[:, 2])
                edge.append(np.stack([thigh, knee, p + thigh - knee, bent]))
            (a, b), length = edge, t1 - t0
            slope = lambda m, q: (m[q, 1] - m[q, 0]) / e * length
            u, wobble = (t[fly] - t0) / length, 1 + .02 * vary * rng.standard_normal(2).clip(-2, 2) + .02 * side[c] * habit[3:5]
            soft = lambda v, limit: float(np.clip(v, -limit, limit))
            thigh = _swing(u, [0, .74, 1], [a[0, 1], lift_thigh * wobble[0], b[0, 0]], [soft(slope(a, 0), 2.), 0, soft(slope(b, 0), 1.6)])
            knee = _swing(u, [0, .40, .93, 1], [a[1, 1], lift_knee * wobble[1], max(np.radians(7), b[1, 0] - .06), b[1, 0]], [soft(slope(a, 1), 5.), 0, 0, soft(slope(b, 1), 2.)])
            ankle = _swing(u, [0, .45, .80, 1], [a[2, 1], np.radians(2), np.radians(-9), b[2, 0]], [soft(slope(a, 2), .7), 0, 0, soft(slope(b, 2), 1.)])
            dy, dz = legs[c].reach(thigh, knee)
            pitch[c][fly] = ankle - thigh + knee
            ay, az = H[fly, i, 1] + dy, H[fly, i, 2] + dz
            # from the ankle back to the point under the ball
            cs, sn = np.cos(pitch[c][fly]), np.sin(pitch[c][fly])
            target[c][fly, 1], target[c][fly, 2] = ay - legs[c].up * cs - legs[c].back * sn, az - legs[c].up * sn + legs[c].back * cs
            toes[c][fly] = a[3, 1] * (1 - _ease(u / .35))
            # the shoe stays clear of the ground: a soft floor that starts and ends at the contacts
            under = target[c][fly, 1] + np.minimum(-SHOE * np.cos(pitch[c][fly]) - TOES * np.sin(np.clip(pitch[c][fly] - toes[c][fly], 0, None)),
                                                   -SHOE * np.cos(pitch[c][fly]) - legs[c].heel * np.sin(np.clip(-pitch[c][fly], 0, None)))
            soft_edge = .010 * np.sin(np.pi * u) + 1e-4
            clear = .022 * np.sin(np.pi * u) ** .7
            target[c][fly, 1] += soft_edge * np.logaddexp(0, (clear - under) / soft_edge)
        # sideways: on its line during stance, then around the leg on the ground
        around = max(.022, apart_feet - mo["step_width"])
        passing = np.interp(t, np.concatenate([[land[k], land[k] + stay[k], *(land[k] + stay[k] + w * (2 * step - stay[k]) for w in (.30, .78))] for k in mine]), np.tile([0, 0, 1., 1.], len(mine)))
        target[c][:, 0] = width[c] + side[c] * around * _ease(passing) + .006 * vary * _smooth_noise(rng, n, fps, .5)[:, 0] * passing + (1 - passing) * 0
    low = {c: target[c][:, 1] - SHOE * np.cos(pitch[c]) + np.minimum(0, -TOES * np.sin(np.clip(pitch[c] - toes[c], 0, None))) for c in SIDES}

    # ---- the whole body: root and legs
    P = shape[None].repeat(n, 1)
    P[:, root] += T(rot + np.radians(.5) * vary * _smooth_noise(rng, n, fps, .8, 3)) * sign
    leg_i = {c: body.index(*[f"{c}_{q}" for q in _LEG]) for c in SIDES}
    rest, weight = T([0., 0., -.3, .8, 0., 0., 0.]), T([.4, .4, .02, .02, .5, .05, .3])
    middle_t = T(centre)
    pelvis_to = lambda k, rows: k + (middle_t[rows] - k[:, hips].mean(1))[:, None]
    planted = {}
    # the knee in the air goes outwards when it would touch the other one: first where the knees are if nothing is done
    line = {c: .5 * (H[:, i, 0] + target[c][:, 0]) - side[c] * mo["knee_in"] * stance[c] for i, c in enumerate("lr")}
    short = np.clip(apart_knees - (line["l"] - line["r"]), 0, .08)
    for c in SIDES:
        a = T(pitch[c])
        R = _rx(a) @ _ry(torch.full_like(a, side[c] * float(np.radians(mo["toe_out"] + 1.2 * habit[5]))))
        planted[c] = T(target[c])[:, None] + torch.einsum("bij,kj->bki", R, foot[c])
        smooth = lambda x: np.convolve(np.pad(x, 4, "edge"), np.hanning(11)[1:-1] / np.hanning(11).sum(), "valid")
        inwards = T(-side[c] * mo["knee_in"] * np.convolve(stance[c], np.ones(5) / 5, "same") + side[c] * smooth(short * (1 - stance[c])) + .004 * vary * _smooth_noise(rng, n, fps, .6)[:, 0])

        def f(q, rows, c=c, inwards=inwards):
            p = P[rows].clone()
            p[:, leg_i[c]] = q
            k = pelvis_to(fk(p), rows)
            hip, knee, ank = (k[:, i] for i in leg_j[c])
            return torch.cat([((k[:, foot_joints[c]] - planted[c][rows]) * 45).flatten(1), (knee[:, 0] - .5 * (hip[:, 0] + ank[:, 0]) - inwards[rows])[:, None] * 12, (q - rest) * weight], 1)
        P[:, leg_i[c]] = solve(f, rest[None].repeat(n, 1), body.low[leg_i[c]], body.high[leg_i[c]], 45)
    ball = body.index("l_ball_bend", "r_ball_bend")
    trial = shape[None].repeat(2, 1)
    trial[1, ball[0]] += .2
    v = body.vertices(trial, identity)
    tips = torch.argmax(v[0, :, 2] * (v[0, :, 1] < v[0, :, 1].min() + .03) * (v[0, :, 0] > 0))
    up = float(torch.sign(v[1, tips, 1] - v[0, tips, 1]))
    for c, i in zip("lr", ball):
        P[:, i] += up * T(toes[c])

    # ---- chest, head and arms
    q = stride(t)
    P[:, body.index(*[f"{c}_{x}{i}_rz" for c in SIDES for x in ("index", "middle", "ring", "pinky") for i in (1, 2, 3)])] = .85
    trunk_i = body.index("spine_bend0", "spine_bend1", "spine_twist0", "spine_twist1", "spine_lean0", "spine_lean1", "neck_bend", "head_bend")
    names = ("clavicle_ry", "clavicle_rz", "uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist", "wrist_ry", "wrist_rz")
    upper = trunk_i + body.index(*[f"{c}_{a}" for c in SIDES for a in names])
    arm = {c: J(f"{c}_uparm", f"{c}_lowarm", f"{c}_wrist", f"{c}_index1", f"{c}_pinky1") for c in SIDES}
    eye = J("l_eye", "l_eye_null")
    size = {c: (float((k0[arm[c][1]] - k0[arm[c][0]]).norm()), float((k0[arm[c][2]] - k0[arm[c][1]]).norm())) for c in SIDES}
    swing = np.radians(np.interp(speed, [2, 3.3, 6], [19, 24, 33])) * mo["arm_swing"]
    # The hands go from the hip to the front of the chest, whatever the elbow. A straighter arm is longer: it is carried
    # further forwards, and swings through a smaller angle.
    half = np.radians(max(mo["elbow_flexion"] - 5, 0) / 2)
    carried = np.arcsin(np.interp(mo["elbow_flexion"], [20, 90], [.36, .53]) / (2 * np.cos(half))) - half - np.radians(11)
    swing *= min(np.sqrt(np.cos(np.radians(42)) / np.cos(half)), 1.)
    chest_turn = mo["trunk_rotation"] * np.radians(np.interp(speed, [2, 6], [8.5, 14])) * np.sin(q + .05 + np.pi)       # against the pelvis
    forward = np.radians(mo["trunk_lean"]) + np.radians(.8) * vary * _smooth_noise(rng, n, fps, 2.)[:, 0] + np.radians(2.) * np.cos(2 * q + .15)
    yaw = _ry(T(chest_turn))
    want, sway = {}, T(np.tan(np.radians(mo["trunk_sway"])) * np.cos(q + .25) + np.radians(.5) * vary * _smooth_noise(rng, n, fps, 1.2)[:, 0])
    wander = {c: _smooth_noise(rng, n, fps, 1.5)[:, 0] for c in SIDES}
    for c in SIDES:
        beat = np.cos(q + (-np.pi / 2 if c == "l" else np.pi / 2) + .10)                   # each arm with the opposite leg
        a = T(swing * (1 + .10 * side[c] * habit[6] + .06 * vary * wander[c]) * beat + carried)              # arm angle, forwards positive
        flexion = T(np.radians(mo["elbow_flexion"] - 5 + 6 * beat - 6 * np.cos(2 * q + .2)).clip(np.radians(4)))
        o, out = side[c], float(np.tan(np.radians(mo["elbows_out"])))
        # a forearm that crosses the body bends the elbow too: this part is taken off, so that the elbow has the angle asked
        # (OpenSim reads 5 degrees more than the angle between the joint centres)
        cross = mo["arms_across"] * (.22 + .16 * torch.sin(a + .2))
        cross = torch.minimum(cross, .7 * torch.tan(flexion.clamp(max=1.3)))                # an almost straight arm cannot cross
        bend = torch.arccos((torch.cos(flexion) * (1 + out ** 2) ** .5 * (1 + cross ** 2) ** .5 + out * cross).clamp(-1, 1))
        along = torch.stack([torch.full_like(a, o * out), -torch.cos(a), torch.sin(a)], 1)
        fore = torch.stack([-o * cross, -torch.cos(a + bend), torch.sin(a + bend)], 1)
        want[c] = tuple(torch.einsum("bij,bj->bi", yaw, torch.nn.functional.normalize(x, dim=1)) * l for x, l in zip((along, fore), size[c]))
    lean_t, turn_t = T(np.degrees(forward)), T(chest_turn)
    start = P[:, upper].clone()
    calm = T([.6, .6, .8, .8, 1.5, 1.5, .8, .8] + [2.5, 2.5, .25, .1, .1, .05, .3, 1., 1.] * 2)

    def g(x, rows):
        p = P[rows].clone()
        p[:, upper] = x
        k = fk(p)
        r = []
        for c in SIDES:
            S, E, W, I, L = (k[:, i] for i in arm[c])
            across_hand = torch.nn.functional.normalize(I - L, dim=-1)
            r += [(E - S - want[c][0][rows]) * 14, (W - E - want[c][1][rows]) * 14, (1 - across_hand[:, 1])[:, None] * .5]
        trunk, line = k[:, shoulders].mean(1) - k[:, hips].mean(1), k[:, shoulders[0]] - k[:, shoulders[1]]
        gaze = k[:, eye[1]] - k[:, eye[0]]
        r += [((90 - _pitch(trunk) - lean_t[rows]) * .15)[:, None], ((trunk[:, 0] - sway[rows] * trunk[:, 1]) * 12)[:, None], ((torch.atan2(-line[:, 2], line[:, 0]) - turn_t[rows]) * 8)[:, None],
              (line[:, 1] * 6)[:, None], ((_pitch(gaze) - mo["gaze"]) * .05)[:, None], (gaze[:, 0] * 20)[:, None]]
        return torch.cat(r + [(x - start[rows]) * calm], 1)
    P[:, upper] = solve(g, start, body.low[upper], body.high[upper], 30, max_step=.2)

    k = fk(P)
    move = (middle_t - k[:, hips].mean(1))[:, None]
    k = k + move
    verts = body.vertices(P, identity) * s + move
    knee = {c: _bend(*(k[:, i] for i in leg_j[c])).cpu().numpy() for c in SIDES}
    away = {c: (k[:, foot_joints[c]] - planted[c]).norm(dim=-1).amax(1).cpu().numpy() * 1000 for c in SIDES}
    error, error_air = max(float((away[c] * stance[c]).max()) for c in SIDES), max(float(away[c].max()) for c in SIDES)
    ground = verts[:, :, 1].amin(1).cpu().numpy()
    checks = {"foot_error_mm": error, "foot_error_in_the_air_mm": error_air, "lowest_skin_mm": float(ground.min()) * 1000, "longest_reach": float(np.max(far)), "lands_ahead": float(ahead), "lowest_shoe_mm": float(min(low[c].min() for c in SIDES)) * 1000,
              **{f"stance_knee_{c}": float(knee[c][stance[c] > 0].max()) if stance[c].any() else 0. for c in SIDES}, **{f"swing_knee_{c}": float(knee[c].max()) for c in SIDES},
              "contact_time": float(stay.mean()), "flight_time": float(step - stay.mean()), "rise": rise, "speed": speed, "cadence": float(mo["cadence"]),
              "largest_step_deg": float(torch.rad2deg((P[1:, 3:68] - P[:-1, 3:68]).abs().max())) * fps / 60. if n > 1 else 0.,
              "bmi": body.bmi(shape[None], identity), "height": float(cfg["body"]["height"])}
    checks["valid"] = bool(error < 8 and error_air < 20 and checks["longest_reach"] < .998 and checks["lowest_shoe_mm"] > -6)
    rest_move = T([0., -sole, 0.])
    truth = {"landmarks": {name: (x * s + move[:, 0]).cpu().numpy() for name, x in body.bone_landmarks(P, shape, identity).items()},
             "standing": {name: (x[0] * s + rest_move).cpu().numpy() for name, x in body.bone_landmarks(shape[None], shape, identity).items()},
             "axes": {name: x.cpu().numpy() for name, x in body.hinge_axes(shape).items()}}
    events = sorted([(float(land[i]), order[i], "foot_strike") for i in range(count)] + [(float(land[i] + stay[i]), order[i], "toe_off") for i in range(count)])
    return {"truth": truth, "rest": (v0 + rest_move).cpu().numpy(), "rest_joints": (k0 + rest_move).cpu().numpy(), "joint_names": body.joints, "sport": "running",
            "vertices": verts.cpu().numpy(), "faces": body.faces, "joints": k.cpu().numpy(), "fps": fps, "speed": speed, "settings": cfg, "checks": checks,
            "toes": np.stack([toes["l"], toes["r"]], 1), "events": [e for e in events if 0 <= e[0] <= t[-1]], "stance": np.stack([stance["l"], stance["r"]], 1)}
