"""A cyclist, built from bike-fitting numbers. No video and no recorded pose is used.

The saddle and the bar are placed so that this body reaches the requested angles, as a fitter would do, on a frame of the
right size: when an angle asks for a bar that no real bike has, the rider gives way, not the bike. Then the pedals turn, the feet follow them, the hands stay on the bar, and small natural variations are added.
"""
from __future__ import annotations

import numpy as np
import torch

from .. import bicycle
from ..body.mhr import MHRBody, solve
from .defaults import AERO, CYCLING as DEFAULTS, STANDING

BB_HEIGHT = .27                                   # bottom bracket above the ground, m
SIDES = {"l": 1., "r": -1.}
_LEG = ("upleg_twist", "upleg_ry", "upleg_rz", "knee_bend", "lowleg_twist", "foot_bend", "foot_lean0")
_ARM = ("clavicle_ry", "clavicle_rz", "uparm_twist", "uparm_ry", "uparm_rz", "elbow_bend", "lowarm_twist", "wrist_ry", "wrist_rz")
BACK = .7                                          # the line from hips to shoulders leans by this much of what the back bends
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
    aero, standing = params.get("bike", {}).get("position", "road") == "aero", bool(params.get("motion", {}).get("standing", False))
    if aero and standing:
        raise ValueError("motion.standing needs bike.position: road, nobody rides out of the saddle on the pads")
    for group, values in DEFAULTS.items():
        values = {**values, **(AERO if aero else {}).get(group, {}), **(STANDING if standing else {}).get(group, {})}
        out[group] = {**values, **{k: v for k, v in params.get(group, {}).items() if k in values}}
    asked, height = params.get("bike", {}), out["body"]["height"]                        # a tall rider has longer cranks and sits further back
    if "crank_length" not in asked:
        out["bike"]["crank_length"] = bicycle.crank_length(height)
    if "saddle_setback" not in asked:
        out["bike"]["saddle_setback"] = bicycle.setback(height, out["bike"]["saddle_setback"])
    return out


@torch.no_grad()
def ride(body: MHRBody, params: dict, seed: int = 0) -> dict:
    cfg = settings(params)
    bike, mo, fps = cfg["bike"], cfg["motion"], float(cfg["camera"]["fps"])
    aero, standing = bike["position"] == "aero", bool(mo["standing"])
    leans = standing and params.get("look", {}).get("scene") == "road"
    rng = np.random.default_rng([seed, 1])
    T, J, dev = body.tensor, body.joint, body.device
    shape, identity = body.random_shape(np.random.default_rng([seed, 0]), cfg["body"]["shape_spread"], cfg["body"]["bmi"], cfg["body"]["figure"])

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
    for c in SIDES:                                                # thumbs close around the hoods
        base[body.index(f"{c}_thumb0_rz", f"{c}_thumb1_rz", f"{c}_thumb2_rz", f"{c}_thumb3_rz")] = T([.35, .4, .7, .6])
    trunk_i, arm_i = body.index(*_TRUNK), {c: body.index(*[f"{c}_{a}" for a in _ARM]) for c in SIDES}
    pelvis_lean, half_back = np.radians(90 - bike["trunk_angle"] - BACK * bike["back_rounding"]), np.radians(bike["back_rounding"]) / 2
    start = T([pelvis_lean, half_back, half_back, -half_back, -half_back] + [0., 0., 0., 0., 0., .4, 0., 0., 0.])
    if aero:
        start = T([pelvis_lean, half_back, half_back, -half_back, -half_back] + [0., 0., 0., 0., 0., 1.5, 0., 0., 0.])
    low = torch.cat([body.low[trunk_i], body.low[arm_i["l"]]]); high = torch.cat([body.high[trunk_i], body.high[arm_i["l"]]])
    eye = J("l_eye", "l_eye_null")
    arm = {c: J(f"{c}_uparm", f"{c}_lowarm", f"{c}_wrist", f"{c}_index1", f"{c}_pinky1") for c in SIDES}

    def with_upper(x):
        p = base[None].repeat(len(x), 1)
        p[:, trunk_i] = x[:, :5]
        for c in SIDES:
            p[:, arm_i[c]] = x[:, 5:]
        return p

    seat_at, room = None, None                                     # known once the saddle is placed

    def bar_at(k):
        """Height of the bar (aero: of the pads) and its place along the bike, for these hands."""
        at = (k[:, arm["l"][1]] if aero else .5 * (k[:, arm["l"][3]] + k[:, arm["l"][4]])) + seat_at - k[:, hips].mean(1)
        y, z = (at[:, 1] - .052, at[:, 2] + .035) if aero else (at[:, 1] - .008, at[:, 2] - .077)
        return y, bicycle.ahead(y, z)

    def bike_fits(k):
        """Pulls the hands (aero: the elbows) towards a place that a bike of this size can reach."""
        if room is None:
            return []
        y, z = bar_at(k)
        over = [room["low"] - y, y - room["high"], room["near"] - z, z - room["far"]]          # soft limits: hard ones make the solver jump around them
        return [torch.nn.functional.softplus(v / .006) * .006 * 120 for v in over] + [(y - .5 * (room["low"] + room["high"])) * 2, (z - .5 * (room["near"] + room["far"])) * 2]

    def upper(x, _):
        k = fk(with_upper(x))
        trunk = k[:, shoulders].mean(1) - k[:, hips].mean(1)
        S, E, W, I, P = (k[:, i] for i in arm["l"])
        reach = W - S
        gaze = k[:, eye[1]] - k[:, eye[0]]
        across = torch.nn.functional.normalize(I - P, dim=-1)
        along = torch.nn.functional.normalize(.5 * (I + P) - W, dim=-1)
        want = T([-.15, -.35, .93])
        if aero:
            fore = W - E
            want = T([0., np.sin(np.radians(bike["forearm_tilt"])), np.cos(np.radians(bike["forearm_tilt"]))])
            return torch.stack([
                (_pitch(trunk) - bike["trunk_angle"]) * .2, (_bend(S, E, W) - bike["elbow_flexion"]) * .25, (_pitch(fore) - bike["forearm_tilt"]) * .1,
                (W[:, 0] - bike["hand_width"] / 2) * 25, (E[:, 0] - bike["pad_width"] / 2) * 25, (_pitch(gaze) - mo["gaze"]) * .05,
                (1 - across[:, 1]) * 2, *((along - want).unbind(1)), *bike_fits(k),
                *(((x - start) * T([5., .5, .5, .5, .5, 1.5, 1.5, .1, .1, .1, .02, .15, .5, .5])).unbind(1))], 1)
        return torch.stack([
            (_pitch(trunk) - bike["trunk_angle"]) * .2,
            (_bend(S, E, W) - bike["elbow_flexion"]) * .1,
            (_pitch(trunk) - _pitch(reach) - (bike["arm_angle"] or 82.)) * (.1 if bike["arm_angle"] or room is None else 0.),
            (W[:, 0] - bike["hand_width"] / 2) * 25,
            (E[:, 0] - .5 * (S[:, 0] + W[:, 0]) - .02) * 12,
            torch.relu(E[:, 1] - .5 * (S[:, 1] + W[:, 1]) + .01) * 15,
            (_pitch(gaze) - mo["gaze"]) * .05,
            (1 - across[:, 1]) * 2, *((along - want).unbind(1)), *bike_fits(k),
            *(((x - start) * T([5., .5, .5, .5, .5, 1.5, 1.5, .3, .3, .1, .02, .15, .5, .5])).unbind(1))], 1)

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
    ankle_noise = {c: T(np.radians(1.5 * noise(.6)[:, 0])) for c in SIDES}
    knee_noise = {c: T(.007 * noise(.6)[:, 0]) for c in SIDES}
    # what makes one leg differ from the other, drawn once per rider
    habit = np.random.default_rng([seed, 2]).standard_normal(5).clip(-2, 2) * mo["asymmetry"] * [1.2, 1.2, .005, .003, 1.5]
    side = {c: dict(zip(("ankle", "toe_down", "knee_out", "knee_sway", "toe_out"), SIDES[c] * habit)) for c in SIDES}
    tired = T(mo["fatigue"] * np.linspace(0, 1, n) ** 1.5)
    turn_scale = {c: T(1 + .12 * noise(1.5)[:, 0]) for c in SIDES}                       # ankle range changes from turn to turn

    def ankle_curve(c, t):
        """Ankle movement around its mean, radians, positive = extended."""
        return np.radians(mo["ankle_range"] + 2 * side[c]["ankle"]) / 2 * torch.cos(t - np.radians(mo["ankle_phase"]))

    def feet(c, t, pitch):
        """Foot joints for a foot pitch (radians, positive = toes down) with the ball of the foot on the pedal."""
        d = side[c]
        R = _rx(pitch) @ _ry(torch.full_like(pitch, SIDES[c] * np.radians(bike["toe_out"] + d["toe_out"])))
        axle = torch.stack([torch.full_like(t, SIDES[c] * bike["pedal_width"]), BB_HEIGHT + bike["crank_length"] * torch.cos(t),
                            bike["crank_length"] * torch.sin(t)], -1)
        return (axle + R @ T([0, bike["cleat_stack"], 0]))[:, None] + torch.einsum("bij,kj->bki", R, foot[c])

    # ---- legs
    leg_i = {c: body.index(*[f"{c}_{q}" for q in _LEG]) for c in SIDES}
    leg_j = {c: J(f"{c}_upleg", f"{c}_lowleg", f"{c}_talocrural") for c in SIDES}
    rest = T([0., 0., -.9, 1.1, 0., 0., 0.])
    weight = T([.4, .4, .02, .02, .5, .05, .3])

    def pelvis_to(k, centre):
        return k + (centre - k[:, hips].mean(1))[:, None]

    def leg(c, target, base_rows, centre, knee_x):
        def f(q, rows):
            p = base_rows[rows].clone()
            p[:, leg_i[c]] = q
            k = pelvis_to(fk(p), centre[rows])
            H, K, A = (k[:, i] for i in leg_j[c])
            r = [((k[:, foot_joints[c]] - target[rows]) * 25).flatten(1), (K[:, 0] - .5 * (H[:, 0] + A[:, 0]) - SIDES[c] * knee_x[rows])[:, None] * 6, (q - rest) * weight]
            return torch.cat(r, 1)
        return f

    def pelvis(deg, rock):
        """Regular part of the pelvis movement: position (m) and rotation (rad)."""
        q = np.radians(deg)
        if off_saddle:                                        # over the leg that pushes, lowest when it has pushed
            return (np.stack([-mo["hip_sway"] * np.sin(q - .3), mo["hip_bounce"] * np.cos(2 * q - .7), .008 * np.sin(2 * q)], 1),
                    np.stack([0 * q, np.radians(3.) * np.cos(q), np.radians(rock) * np.sin(q + .2)], 1))
        return (np.stack([.006 * np.sin(q + .4), .003 * np.cos(2 * q), .002 * np.sin(2 * q)], 1),
                np.stack([0 * q, np.radians(1.5) * np.cos(q), np.radians(rock) * np.sin(q + .4)], 1))

    root = body.index("root_rx", "root_ry", "root_rz")
    off_saddle, middle = False, np.array([0., 0., -bike["saddle_setback"]])
    knee_habit = {c: (lambda t, c=c: mo["knee_out"] + side[c]["knee_out"] + (mo["knee_sway"] + side[c]["knee_sway"])
                      * torch.cos(t - np.radians(mo["knee_sway_phase"]))) for c in SIDES}
    turn_deg = np.arange(0, 360, 15.)
    regular = {"r": T(np.radians(turn_deg)), "l": T(np.radians(turn_deg + 180))}
    warm = {c: rest[None].repeat(len(turn_deg), 1) for c in SIDES}

    pos, rot = pelvis(turn_deg, mo["pelvis_rock"])
    turn_p = base[None].repeat(len(turn_deg), 1)
    turn_p[:, root] += T(rot)
    foot_mean = {c: np.radians(mo["toe_down"] + side[c]["toe_down"]) for c in SIDES}
    pitch = {c: foot_mean[c] + ankle_curve(c, regular[c]) for c in SIDES}

    def smooth(t, value, at):
        """Keep the mean and the first two harmonics of a turn."""
        waves = lambda a: torch.stack([torch.ones_like(a)] + [g(m * a) for m in (1, 2) for g in (torch.cos, torch.sin)], 1)
        return (waves(at) @ torch.linalg.lstsq(waves(t), value[:, None]).solution)[:, 0]

    def one_turn(height, steps):
        """Solve a regular turn. Returns the smallest knee flexion (mean of both legs) and moves the foot pitch
        so that foot and shin together give the requested ankle movement."""
        centre = T(np.array([0., height, middle[2]]) + pos)
        flexion = []
        for c in SIDES:
            f = leg(c, feet(c, regular[c], pitch[c]), turn_p, centre, knee_habit[c](regular[c]))
            warm[c] = solve(f, warm[c], body.low[leg_i[c]], body.high[leg_i[c]], steps)
            q = turn_p.clone()
            q[:, leg_i[c]] = warm[c]
            k = fk(q)
            H, K, A = (k[:, i] for i in leg_j[c])
            extended = -torch.deg2rad(_bend(K, A, k[:, foot_joints[c][2]]))
            pitch[c] = pitch[c] + .5 * smooth(regular[c], ankle_curve(c, regular[c]) - extended, regular[c])
            pitch[c] = pitch[c] - pitch[c].mean() + foot_mean[c]
            flexion.append(float(_bend(H, K, A).min()))
        return np.mean(flexion)

    # saddle height that gives the requested knee flexion, found together with the foot pitch
    def fit_height(height, knee_wanted, again=False, close=.2):
        one_turn(height, 8 if again else 30)
        for step in range(25):
            gap = knee_wanted - one_turn(height, 6)
            if step > (5 if close < 1 else 2) and abs(gap) < close:          # the foot pitch settles too
                break
            height -= float(np.clip(gap / 550., -.02, .02))           # about 4 to 6 degrees per centimetre
        return height

    under = (v0 * s).cpu().numpy(), (k0[hips].mean(0)).cpu().numpy()
    under = (np.abs(np.abs(under[0][:, 0]) - .0475) < .0275) & (under[0][:, 1] > under[1][1] - .14) & (under[0][:, 1] < under[1][1] + .02) & (under[0][:, 2] < under[1][2])
    under, saddle_y = T(under).bool(), BB_HEIGHT + .42 * cfg["body"]["height"]
    for turn in range(3):                                             # saddle, then hands within reach of the bike, then saddle again
        saddle_y = fit_height(saddle_y, bike["knee_flexion_min"], again=turn > 0, close=.2 if turn == 2 else 2.)
        seat = np.array([0., saddle_y, -bike["saddle_setback"]])      # middle of the hips on the saddle
        saddle_top = saddle_y + float((body.vertices(base[None], identity)[0] * s - still[hips].mean(0))[under, 1].min())
        if turn < 2:
            seat_at, room = T(seat), bicycle.reach(cfg["body"]["height"], saddle_top, BB_HEIGHT, aero)
            near, far, slide = room["near"], room["far"], .03 if turn == 0 and "saddle_setback" not in params.get("bike", {}) else 0.
            room |= {"near": near - slide, "far": far + slide}
            x = solve(upper, x, low, high, 60, damping=.05, max_step=.08)
            base = with_upper(x)[0]
            still = fk(base[None])[0]
            if slide:                                                 # a fitter slides the saddle before looking for another stem
                z = float(bar_at(still[None])[1])
                bike["saddle_setback"] += float(np.clip(z - np.clip(z, near + .005, far - .005), -slide, slide))
                middle = np.array([0., 0., -bike["saddle_setback"]])
            turn_p = base[None].repeat(len(turn_deg), 1)
            turn_p[:, root] += T(rot)
    middle = seat
    if standing:                                                      # same bike, the rider gets up: the hands stay where they were
        held, off_saddle = still + T(seat) - still[hips].mean(0), True
        pos, rot = pelvis(turn_deg, mo["pelvis_rock"])
        middle = seat + [0., .06, mo["standing_forward"]]
        for _ in range(3):
            def up(x, _rows):
                k = fk(with_upper(x))
                k = k + (T(middle) - k[:, hips].mean(1))[:, None]
                S, E, W = (k[:, i] for i in arm["l"][:3])
                trunk = k[:, shoulders].mean(1) - k[:, hips].mean(1)
                hand = ((k[:, arm["l"][2:]] - held[arm["l"][2:]]) * 40).flatten(1)
                own = torch.stack([(_pitch(trunk) - mo["standing_trunk"]) * .12, (_pitch(k[:, eye[1]] - k[:, eye[0]]) - mo["gaze"]) * .05,
                                   (E[:, 0] - .5 * (S[:, 0] + W[:, 0]) - .03) * 10, torch.relu(8 - _bend(S, E, W)) * .2], 1)
                return torch.cat([hand, own, (x - x0) * T([.3, 1., 1., .8, .8, 1., 1., .2, .2, .1, .05, .2, .5, .5])], 1)
            x0 = x
            x = solve(up, x, low, high, 40, max_step=.15)
            base = with_upper(x)[0]
            turn_p = base[None].repeat(len(turn_deg), 1)
            turn_p[:, root] += T(rot)
            middle = middle * [1, 0, 1] + [0, fit_height(middle[1], mo["standing_knee"]), 0]
        still = fk(base[None])[0]

    def shin_part(c, t):
        """Foot pitch without the ankle movement, as a smooth function of the crank angle."""
        return smooth(regular[c], pitch[c] - ankle_curve(c, regular[c]), t)

    # ---- every frame: the pelvis sways a little, the hands do not move
    pos, rot = pelvis(theta, mo["pelvis_rock"] * (1 + .5 * tired.cpu().numpy()))
    centre = T(middle + pos + noise(1., 3) * [.004, .002, .003])
    lean = np.radians(mo["bike_lean"] * leans * (1 + .12 * noise(1.5)[:, 0])) * np.sin(np.radians(theta) - .2)       # away from the leg that pushes
    tilt = torch.stack([torch.stack([T(np.cos(lean)), T(np.sin(lean)), T(0 * lean)], 1), torch.stack([T(-np.sin(lean)), T(np.cos(lean)), T(0 * lean)], 1),
                        T([0., 0., 1.]).expand(n, 3)], 1)                     # around the line where the wheels touch the ground
    on_the_bike = lambda x: torch.einsum("bij,bkj->bki", tilt, x.expand(n, -1, 3))
    P = base[None].repeat(n, 1)
    P[:, root] += T(rot + np.radians(np.stack([.6 * noise(1.)[:, 0], noise(.8)[:, 0], .7 * noise(.8)[:, 0]], 1)))
    pedal = {c: on_the_bike(feet(c, crank[c], shin_part(c, crank[c]) + ankle_curve(c, crank[c]) * turn_scale[c] + ankle_noise[c] - .1 * tired)) for c in SIDES}
    for _ in range(5):
        for c in SIDES:
            f = leg(c, pedal[c], P, centre, knee_habit[c](crank[c]) + knee_noise[c] + .015 * tired)
            nearest = (torch.cos(crank[c][:, None] - regular[c][None])).argmax(1)
            P[:, leg_i[c]] = solve(f, warm[c][nearest], body.low[leg_i[c]], body.high[leg_i[c]], 30)
        if not standing:
            break
        k = pelvis_to(fk(P), centre)                                  # a leg that is too short for the pedal: the hips come down a little
        straightest = min(float(_bend(*(k[:, i] for i in leg_j[c])).min()) for c in SIDES)
        missing = max(float((k[:, foot_joints[c]] - pedal[c]).norm(dim=-1).max()) for c in SIDES)
        down = max(0., 8. - straightest) / 700 + max(0., missing - .004) * .8
        if down < .001:
            break
        middle = middle - [0, min(down, .03), 0]
        centre = centre - T([0., min(down, .03), 0.])
    hand_j = {c: arm[c][2:] for c in SIDES}
    offset = T(middle) - still[hips].mean(0)
    fixed = held if standing else still + offset                       # the bike does not change when the rider gets up
    grip = {c: on_the_bike(fixed[hand_j[c]]) for c in SIDES}
    head_i = body.index("spine_bend0", "spine_bend1", "spine_lean0", "spine_lean1", "spine_twist0", "spine_twist1")
    both = head_i + arm_i["l"] + arm_i["r"]
    chest = still[shoulders].mean(0) + offset
    chest_move = T(np.stack([-.006 * np.sin(np.radians(theta)), .003 * np.cos(2 * np.radians(theta) + .6), 0 * theta], 1) + noise(1., 3) * [.008, .006, .008])

    def arms(q, rows):
        p = P[rows].clone()
        p[:, both] = q
        k = pelvis_to(fk(p), centre[rows])
        r = [((k[:, hand_j[c]] - grip[c][rows]) * 80).flatten(1) for c in SIDES]
        if aero:                                                      # the elbows rest on the pads
            r += [(k[:, arm[c][1]] - fixed[arm[c][1]]) * 40 for c in SIDES]
        return torch.cat(r + [(k[:, shoulders].mean(1) - chest - chest_move[rows]) * 8, (q - base[both]) * .3], 1)

    P[:, both] = solve(arms, base[both][None].repeat(n, 1), body.low[both], body.high[both], 15, max_step=.1)

    k = fk(P)
    move = (centre - k[:, hips].mean(1))[:, None]
    k = k + move
    verts = body.vertices(P, identity) * s + move
    knee = {c: _bend(*(k[:, i] for i in leg_j[c])) for c in SIDES}
    trunk = k[:, shoulders].mean(1) - k[:, hips].mean(1)
    def lateral(c):
        H, K, A = (k[:, i] for i in leg_j[c])
        return SIDES[c] * (K[:, 0] - .5 * (H[:, 0] + A[:, 0])) * 1000

    def span(v):
        return float(torch.quantile(v, .98) - torch.quantile(v, .02))

    ankle = {c: _bend(k[:, leg_j[c][1]], k[:, leg_j[c][2]], k[:, foot_joints[c][2]]) for c in SIDES}
    checks = {
        **{f"ankle_range_{c}": span(ankle[c]) for c in SIDES}, **{f"knee_side_range_mm_{c}": span(lateral(c)) for c in SIDES},
        **{f"knee_side_mean_mm_{c}": float(lateral(c).mean()) for c in SIDES},
        "pedal_error_mm": max(float((k[:, foot_joints[c]] - pedal[c]).norm(dim=-1).max()) for c in SIDES) * 1000,
        "hand_error_mm": max(float((k[:, hand_j[c]] - grip[c]).norm(dim=-1).max()) for c in SIDES) * 1000,
        "knee_flexion_min": float(.5 * sum(torch.quantile(knee[c], .02) for c in SIDES)), "knee_flexion_max": float(.5 * sum(torch.quantile(knee[c], .98) for c in SIDES)),
        "trunk_angle": float(_pitch(trunk).mean()), "elbow_flexion": float(_bend(*(k[:, i] for i in arm["l"][:3])).mean()),
        "largest_step_deg": float(torch.rad2deg((P[1:, 3:68] - P[:-1, 3:68]).abs().max())) * fps / 30.,
        "bmi": body.bmi(shape[None], identity), "saddle_height": saddle_y - BB_HEIGHT, "height": float(cfg["body"]["height"]),
    }
    hands = np.stack([fixed[hand_j[c]][0].cpu().numpy() for c in ("l", "r")])
    knuckles = np.stack([fixed[hand_j[c][1:]].mean(0).cpu().numpy() for c in ("l", "r")])
    elbows = np.stack([fixed[arm[c][1]].cpu().numpy() for c in ("l", "r")])
    checks["bike"] = bicycle.build(cfg["body"]["height"], BB_HEIGHT, saddle_top + .010, seat[2], hands, knuckles, elbows if aero else None)["measures"]
    checks["odd_bike"] = bicycle.odd(checks["bike"])
    # some draws ask for the impossible, for instance a very high saddle with the heel down
    checks["valid"] = bool(not checks["odd_bike"] and checks["pedal_error_mm"] < 8 and checks["hand_error_mm"] < 2 and checks["knee_flexion_min"] > 5)
    carried = {name: (v * s + move[:, 0]).cpu().numpy() for name, v in body.bone_landmarks(P, shape, identity).items()}
    rest = shape.clone()
    rest_move = T([0., -sole, 0.])
    standing = {name: (v[0] * s + rest_move).cpu().numpy() for name, v in body.bone_landmarks(rest[None], rest, identity).items()}
    truth = {"landmarks": carried, "standing": standing, "axes": {k_: v.cpu().numpy() for k_, v in body.hinge_axes(rest).items()}}
    return {"truth": truth, "rest": (v0 * s + rest_move).cpu().numpy(), "rest_joints": (k0 + rest_move).cpu().numpy(), "joint_names": body.joints,
            "knuckles": knuckles, "sport": "cycling", "vertices": verts.cpu().numpy(), "faces": body.faces, "joints": k.cpu().numpy(), "crank_angle": theta, "fps": fps,
            "hands": hands, "elbows": elbows,
            "saddle": seat, "saddle_top": np.array([saddle_top]), "bike_lean": lean,
            "settings": cfg, "checks": checks}
