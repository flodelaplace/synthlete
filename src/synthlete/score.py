"""Compare estimated joint angles with the ground truth, one number per angle and per clip.

Both files are OpenSim .mot files or CSV files with a `time` column in seconds. Angles are compared in degrees on the
truth's time stamps, over the period both files cover. Nothing is shifted in time or in value to look better: the
constant offset is reported on its own line instead.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

# pelvis position is in metres, not an angle
_NOT_ANGLES = ("_tx", "_ty", "_tz")


def read_angles(path) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    path = Path(path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    degrees = True
    if path.suffix.lower() in (".mot", ".sto"):
        end = next((i for i, line in enumerate(lines) if line.strip().lower() == "endheader"), None)
        if end is None:
            raise ValueError(f"{path}: no 'endheader' line")
        for line in lines[:end]:
            if line.replace(" ", "").lower().startswith("indegrees="):
                degrees = line.split("=")[1].strip().lower() == "yes"
        rows = [line.split() for line in lines[end + 1:] if line.strip()]
    else:
        rows = [row for row in csv.reader(lines) if row]
    names = [n.strip() for n in rows[0]]
    if "time" not in names:
        raise ValueError(f"{path}: no 'time' column")
    data = np.array([[float(x) if x.strip() else np.nan for x in row] for row in rows[1:]], dtype=float)
    time = data[:, names.index("time")]
    if len(time) < 2 or np.any(np.diff(time) <= 0):
        raise ValueError(f"{path}: time must increase")
    angles = {}
    for i, name in enumerate(names):
        if name == "time" or name.endswith(_NOT_ANGLES):
            continue
        angles[name] = data[:, i] if degrees else np.degrees(data[:, i])
    return time, angles


def compare(truth_path, estimate_path) -> dict[str, dict[str, float]]:
    t, truth = read_angles(truth_path)
    te, estimate = read_angles(estimate_path)
    inside = (t >= te[0] - 1e-6) & (t <= te[-1] + 1e-6)
    if inside.sum() < 2:
        raise ValueError("the two files do not overlap in time")
    result = {}
    for name in truth:
        if name not in estimate:
            continue
        ok = np.isfinite(estimate[name])
        if ok.sum() < 2:
            continue
        # unwrap first, so that 179 -> -179 is not interpolated through 0
        e = np.interp(t[inside], te[ok], np.degrees(np.unwrap(np.radians(estimate[name][ok]))))
        g = np.degrees(np.unwrap(np.radians(truth[name][inside])))
        d = e - g
        d = d - 360 * np.round(np.nanmean(d) / 360)
        valid = np.isfinite(d)
        if valid.sum() < 2:
            continue
        d, e, g = d[valid], e[valid], g[valid]
        result[name] = {
            "rmse": float(np.sqrt(np.mean(d ** 2))),
            "offset": float(np.mean(d)),
            "rmse_without_offset": float(np.std(d)),
            "range_error": float(np.ptp(e) - np.ptp(g)),
            "frames": int(valid.sum()),
            "coverage": float(valid.sum() / len(t)),
        }
    if not result:
        raise ValueError("no angle has the same name in both files")
    return result
