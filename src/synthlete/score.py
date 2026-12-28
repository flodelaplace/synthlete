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


def compare_folder(truth_folder, estimate_folder) -> dict:
    """Every clip of a folder. Estimates are named like the clips: name.mot, name.csv, or name/angles.mot.

    Left and right count together. A clip without an estimate is listed as missing: it never improves a mean in silence.
    """
    estimates, clips, missing = Path(estimate_folder), {}, []
    for truth in sorted(Path(truth_folder).glob("*/angles.mot")):
        name = truth.parent.name
        tries = [estimates / f"{name}{end}" for end in (".mot", ".sto", ".csv")] + [estimates / name / f"angles{end}" for end in (".mot", ".sto", ".csv")]
        found = next((f for f in tries if f.exists()), None)
        if found is None:
            missing.append(name)
        else:
            clips[name] = compare(truth, found)
    if not clips and not missing:
        raise ValueError(f"no clip with angles.mot in {truth_folder}")
    if not clips:
        raise ValueError(f"no estimate found in {estimates}: name them like the clips, for example {missing[0]}.mot")
    table: dict[str, dict[str, list]] = {}
    for result in clips.values():
        for angle, r in result.items():
            both = angle[:-2] if angle.endswith(("_l", "_r")) else angle
            table.setdefault(both, {}).setdefault("rmse", []).append(r["rmse"])
            table[both].setdefault("offset", []).append(r["offset"])
    angles = {k: {"rmse": float(np.mean(v["rmse"])), "worst": float(np.max(v["rmse"])), "offset": float(np.mean(v["offset"])), "curves": len(v["rmse"])} for k, v in table.items()}
    partial = [n for n, r in clips.items() if min(x["coverage"] for x in r.values()) < .9]
    return {"clips": len(clips), "missing": missing, "partial": partial, "angles": angles, "by_clip": clips}
