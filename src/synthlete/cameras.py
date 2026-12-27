"""Several fixed cameras around the athlete, as in a laboratory: where they stand, when they start, and their calibration files.

    cameras: {count: 4, desync: 0.3}                 four cameras all around, started by hand within 0.3 s
    cameras:                                         or one by one
      - {azimuth: 45, distance: 3.4, height: 1.2}
      - {azimuth: -45, distance: 3.4, height: 1.2, delay: 0.12}

Azimuth: 0 = in front of the athlete, 90 = on their left, -90 = on their right, 180 = behind.

Calibration files use the laboratory axes X to the athlete's right, Y ahead, Z up. Pose2Sim turns Z-up into the Y-up axes of OpenSim,
so what it finds can be compared with markers.trc and angles.mot without any change.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

LAB = np.array([[-1., 0., 0.], [0., 0., 1.], [0., 1., 0.]])      # Synthlete axes (X left, Y up, Z ahead) to laboratory axes
RING = {"count": 4, "first": 45., "spread": 360., "desync": 0.}
EACH = ("azimuth", "distance", "height", "field_of_view")
LIMITS = {"azimuth": (-360, 360), "distance": (1.5, 8), "height": (.1, 3), "field_of_view": (20, 110)}


def expand(settings: dict, defaults: dict, seed: int) -> list[dict] | None:
    """One full description per camera, or None when there is a single camera."""
    asked = settings.get("cameras")
    if asked is None:
        return None
    common = {**defaults, **settings.get("camera", {})}
    if isinstance(asked, dict):
        unknown = set(asked) - set(RING) - set(EACH[1:])
        if unknown:
            raise ValueError(f"cameras: unknown setting {', '.join(sorted(unknown))}")
        ring = {**RING, **asked}
        count, spread = int(ring["count"]), float(ring["spread"])
        step = spread / count if spread >= 360 else spread / max(count - 1, 1)
        late = np.random.default_rng([seed, 11]).uniform(0, float(ring["desync"]), count)
        asked = [{"azimuth": (float(ring["first"]) + i * step + 180) % 360 - 180, "delay": float(late[i]), **{k: ring[k] for k in EACH[1:] if k in ring}} for i in range(count)]
    if not 2 <= len(asked) <= 24:
        raise ValueError("cameras: between 2 and 24")
    out = []
    for i, one in enumerate(asked):
        unknown = set(one) - {"name", "delay", *EACH}
        if unknown:
            raise ValueError(f"cameras: unknown setting {', '.join(sorted(unknown))}")
        c = {"name": f"cam{i + 1:02d}", "delay": 0., **{k: common[k] for k in EACH[1:]}, "azimuth": common["azimuth"], **one, "type": "tripod", "side": "left", "fps": common["fps"]}
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", c["name"]):
            raise ValueError(f"cameras: use letters, digits and _ in the name {c['name']!r}")
        for k, (low, high) in LIMITS.items():
            if not low <= float(c[k]) <= high:
                raise ValueError(f"cameras: {k} of {c['name']} must be between {low} and {high}")
        out.append(c)
    if len({c["name"] for c in out}) < len(out):
        raise ValueError("cameras: two cameras have the same name")
    first = min(float(c["delay"]) for c in out)                   # the clock starts with the first camera
    for c in out:
        c["delay"] = round(float(c["delay"]) - first, 5)
    if max(c["delay"] for c in out) > 5:
        raise ValueError("cameras: delays of 5 seconds at most")
    return out


def between(x: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Values of x (first axis = pictures) at fractional picture numbers, by a smooth curve through the four nearest."""
    at = np.asarray(at, float)
    i = np.clip(np.floor(at + 1e-9).astype(int), 0, len(x) - 1)
    u = (at - i).reshape(-1, *[1] * (x.ndim - 1))
    if np.abs(u).max() < 1e-6:
        return x[i]
    a, b, c, d = (x[np.clip(i + k, 0, len(x) - 1)].astype(float) for k in (-1, 0, 1, 2))
    return b + .5 * u * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a)))


def calibration(cameras: list[dict], width: int, height: int) -> list[dict]:
    """OpenCV convention in laboratory axes: p = K (R X + t), metres."""
    out = []
    for c in cameras:
        r = np.array(c["rotation"]) @ LAB.T
        p = LAB @ np.array(c["position"])
        out.append({"name": c["name"], "size": [width, height], "K": np.array(c["camera_matrix"], float), "R": r, "t": -r @ p, "position": p, "delay": c["delay"]})
    return out


def rodrigues(r: np.ndarray) -> np.ndarray:
    """Rotation matrix to axis times angle, also close to half a turn."""
    w, v = np.linalg.eigh((r + r.T) / 2)
    angle = np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))
    axis = v[:, 2]
    skew = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return axis * angle * (-1. if skew @ axis < 0 else 1.)


def write(folder, cameras: list[dict], width: int, height: int, fps: float) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    calib = calibration(cameras, width, height)
    numbers = lambda v: ", ".join(repr(round(float(x), 10)) for x in np.ravel(v))

    # Pose2Sim. Anipose, FreeMoCap and Caliscope use the same layout
    text = ""
    for c in calib:
        rows = ", ".join(f"[ {numbers(row)}]" for row in c["K"])
        text += (f"[{c['name']}]\nname = \"{c['name']}\"\nsize = [ {float(width)}, {float(height)}]\nmatrix = [ {rows}]\ndistortions = [ 0.0, 0.0, 0.0, 0.0]\n"
                 f"rotation = [ {numbers(rodrigues(c['R']))}]\ntranslation = [ {numbers(c['t'])}]\nfisheye = false\n\n")
    (folder / "Calib.toml").write_text(text + "[metadata]\nadjusted = false\nerror = 0.0\n")

    # EasyMocap: two files in the format of OpenCV
    def matrix(name, m):
        m = np.atleast_2d(m)
        return f"{name}: !!opencv-matrix\n   rows: {m.shape[0]}\n   cols: {m.shape[1]}\n   dt: d\n   data: [ {numbers(m)} ]\n"
    head = "%YAML:1.0\n---\nnames:\n" + "".join(f'   - "{c["name"]}"\n' for c in calib)
    easy = folder / "easymocap"
    easy.mkdir(exist_ok=True)
    (easy / "intri.yml").write_text(head + "".join(matrix(f"K_{c['name']}", c["K"]) + matrix(f"dist_{c['name']}", np.zeros((1, 5))) for c in calib))
    (easy / "extri.yml").write_text(head + "".join(matrix(f"R_{c['name']}", rodrigues(c["R"])[:, None]) + matrix(f"Rot_{c['name']}", c["R"]) + matrix(f"T_{c['name']}", c["t"][:, None]) for c in calib))

    # Qualisys: camera to world, axes turned by half a turn around x, millimetres, lens in 64ths of a pixel
    q = '<?xml version="1.0" encoding="ASCII"?>\n<calibration created="synthlete" source="synthlete" type="regular">\n  <results min-max-diff="0.0" std-dev="0.0"/>\n  <cameras>\n'
    fov = f'left="0" top="0" right="{width - 1}" bottom="{height - 1}"'
    for c in calib:
        r = np.diag([1., -1., -1.]) @ c["R"]                      # the file lists it column by column
        cells = " ".join(f'r{i + 1}{j + 1}="{r[i, j]:.12f}"' for i in range(3) for j in range(3))
        x, y, z = c["position"] * 1000
        k = c["K"] * 64
        q += (f'    <camera active="1" avg-residual="0.0" model="none" point-count="0" serial="{c["name"]}" viewrotation="0">\n'
              + "".join(f"      <{n} {fov}/>\n" for n in ("fov_marker", "fov_marker_max", "fov_video", "fov_video_max"))
              + f'      <transform x="{x:.6f}" y="{y:.6f}" z="{z:.6f}" {cells}/>\n'
              + f'      <intrinsic focallength="0.0" sensorMinU="0.0" sensorMaxU="{width * 64}" sensorMinV="0.0" sensorMaxV="{height * 64}" focalLengthU="{k[0, 0]:.6f}" focalLengthV="{k[1, 1]:.6f}" '
              f'centerPointU="{k[0, 2]:.6f}" centerPointV="{k[1, 2]:.6f}" skew="0.0" radialDistortion1="0.0" radialDistortion2="0.0" radialDistortion3="0.0" tangentalDistortion1="0.0" tangentalDistortion2="0.0"/>\n    </camera>\n')
    (folder / "qualisys").mkdir(exist_ok=True)
    (folder / "qualisys" / "calibration.qca.txt").write_text(q + "  </cameras>\n</calibration>\n")

    # plain matrices, for everything else
    (folder / "cameras.json").write_text(json.dumps({
        "convention": "OpenCV: pixel = K (R X + t). x to the right of the picture, y down. No lens distortion.",
        "axes": "X to the athlete's right, Y ahead, Z up. Metres. OpenSim axes: x = Y, y = Z, z = X.",
        "fps": fps, "cameras": [{"name": c["name"], "size": c["size"], "K": c["K"].tolist(), "distortion": [0.] * 5, "R": c["R"].tolist(), "rotation_vector": rodrigues(c["R"]).tolist(),
                                 "t": c["t"].tolist(), "projection": (c["K"] @ np.c_[c["R"], c["t"]]).tolist(), "position": c["position"].tolist(), "delay_s": c["delay"]} for c in calib]}, indent=1))
    lines = ["camera,starts_at_s,starts_at_picture"] + [f"{c['name']},{c['delay']:.5f},{c['delay'] * fps:.3f}" for c in calib]
    (folder / "synchronisation.csv").write_text("\n".join(lines) + "\n")
