"""A bike of the right size. The rider can only hold a bar that a real frame, stem and fork can reach.

Lengths in metres, Y up, Z forward from the bottom bracket. Only NumPy: the movement and the pictures both read it.
"""
from __future__ import annotations

import math

import numpy as np

RADIUS = .336                                     # 700C wheel with a 25 mm tyre
CHAINSTAY_Z, HEAD_ANGLE, SEAT_ANGLE = -.410, 73., 73.5
FORK_Y = .70                                      # top of the fork above the ground
SLOPE = 1 / math.tan(math.radians(HEAD_ANGLE))
FORK_AHEAD = .043 + (FORK_Y - RADIUS) * SLOPE     # front axle ahead of the top of the fork
STEM, SPACERS = (.07, .13), .04
HEAD_TUBE = (.08, .24)


def size(height: float) -> float:
    """0 = smallest usual frame (rider of 1.50 m), 1 = largest (1.95 m)."""
    return float(np.clip((height - 1.50) / .45, 0, 1))


def crank_length(height: float) -> float:
    return round(float(np.interp(height, [1.50, 1.60, 1.70, 1.80, 1.90, 2.00], [.160, .165, .170, .1725, .175, .1775])) / .0025) * .0025


def setback(height: float, usual: float) -> float:
    """Hips behind the bottom bracket: the seat tube is tilted, so a higher saddle is further back."""
    return usual * height / 1.75


def reach(height: float, saddle_top: float, bb: float, aero: bool) -> dict:
    """Where the bar can be (aero: where the pads can be). `ahead` is measured along the ground after removing the tilt
    of the steering axis, so the same limits hold at every height."""
    t = size(height)
    fork = .575 + .045 * t - FORK_AHEAD
    if aero:
        low, high = bb + .545 + .045 * t, bb + .62 + .10 * t
        return {"low": low, "high": max(low + .02, min(high, saddle_top - .01)), "near": fork - .01, "far": fork + .13}
    low, high = bb + .53 + .06 * t, bb + .625 + .095 * t
    return {"low": low, "high": max(low + .02, min(high, saddle_top + .02)), "near": fork - .012 + STEM[0], "far": fork + .012 + STEM[1]}


def ahead(y, z):
    return z + (y - FORK_Y) * SLOPE


def road_bar(hands, knuckles) -> tuple[np.ndarray, dict, np.ndarray]:
    """Centre of the bar, hoods and direction of the hands."""
    along = (knuckles - hands).mean(0) * [0, 1, 1]
    along = along / np.linalg.norm(along)
    hood = {s: knuckles[i] + along * .005 + [-.022 * s, -.012, 0] for i, s in enumerate((1, -1))}
    mean = np.mean(list(hood.values()), 0)
    return np.array([0, mean[1] + .004, mean[2] - .082]), hood, along


def pads(elbows) -> dict:
    return {s: elbows[i] - [0, .052, -.035] for i, s in enumerate((1, -1))}


def build(height: float, bb: float, saddle_top: float, saddle_z: float, hands, knuckles, elbows=None) -> dict:
    """Every point of the frame, and its measures. Give the elbows for a time trial bike."""
    t, aero = size(height), elbows is not None
    hands, knuckles = np.asarray(hands, float), np.asarray(knuckles, float)
    bar, hood, along = road_bar(hands, knuckles)
    lowest = FORK_Y + (HEAD_TUBE[0] + .035) / math.hypot(1, SLOPE)
    front = .575 + .045 * t
    if aero:                                      # the bar does not touch the rider: the frame says where it is
        pad = np.mean(list(pads(np.asarray(elbows, float)).values()), 0)
        y = max(min(pad[1] - .055, bb + .50 + .11 * t), lowest - .01)
        front += float(np.clip(ahead(pad[1], pad[2]) + .02 - .080 - (front - FORK_AHEAD), -.012, .012))
        bar = np.array([0, y, front - FORK_AHEAD - (y - FORK_Y) * SLOPE + .080])
    else:
        front += float(np.clip(ahead(bar[1], bar[2]) - .10 - (front - FORK_AHEAD), -.012, .012))
    crown = np.array([0, FORK_Y, front - FORK_AHEAD])
    steer = np.array([0, 1, -SLOPE]) / math.hypot(1, SLOPE)
    usual = HEAD_TUBE[0] + .02 + (HEAD_TUBE[1] - HEAD_TUBE[0] - .02) * t
    clamp = float(np.clip((bar[1] - .008 - FORK_Y) / steer[1], HEAD_TUBE[0] + .035, HEAD_TUBE[1] + .035 + SPACERS))      # stem, along the steering axis
    tube = float(np.clip(usual, max(HEAD_TUBE[0], clamp - .035 - SPACERS), clamp - .035))
    stem = crown + steer * clamp
    lean = np.array([0, math.sin(math.radians(SEAT_ANGLE)), -math.cos(math.radians(SEAT_ANGLE))])
    centre = np.array([0, bb, 0.])
    post = np.array([0, saddle_top - .062, saddle_z + .015])
    seat_top = centre + lean * ((min(bb + .42 + .15 * t, post[1] - .10) - bb) / lean[1])
    head_top = crown + steer * tube
    measures = {"wheelbase": front - CHAINSTAY_Z, "stack": head_top[1] - bb, "reach": head_top[2], "head_tube": tube, "spacers": clamp - tube - .035,
                "stem_length": float(np.linalg.norm(bar - stem)), "stem_rise": math.degrees(math.atan2(bar[1] - stem[1], bar[2] - stem[2])),
                "bar_below_saddle": saddle_top - bar[1], "saddle_height": saddle_top - bb}
    if aero:
        measures |= {"pads_below_saddle": saddle_top - pad[1], "pads_above_bar": pad[1] - bar[1], "pads_ahead_of_bar": pad[2] - bar[2]}
    return {"bar": bar, "hood": hood, "along": along, "crown": crown, "steer": steer, "head_top": head_top, "stem": stem, "lean": lean, "post": post,
            "seat_top": seat_top, "front": np.array([0, RADIUS, front]), "rear": np.array([0, RADIUS, CHAINSTAY_Z]), "measures": {k: float(v) for k, v in measures.items()}}


def odd(measures: dict) -> list[str]:
    """What nobody would find on a real bike."""
    found = []
    if not .93 <= measures["wheelbase"] <= 1.07:
        found.append("wheelbase")
    if "pads_below_saddle" in measures:
        if not .015 <= measures["pads_above_bar"] <= .17 or not -.12 <= measures["pads_ahead_of_bar"] <= .07:
            found.append("pads")
    elif not .045 <= measures["stem_length"] <= .150 or abs(measures["stem_rise"]) > 30:
        found.append("stem")
    if not -.09 <= measures["bar_below_saddle"] <= .26:
        found.append("bar height")
    return found
