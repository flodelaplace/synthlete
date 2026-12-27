"""How exact is the ground truth? Bend one joint of the avatar by a known angle and read it back in OpenSim.

python tools/check_truth.py measure <people, for example 0-4> <result.json>
python tools/check_truth.py draw <picture.png> <result.json>...
"""
import json
import sys

import numpy as np

JOINTS = {"Hip flexion": ("l_upleg_rz", -1, "hip_flexion_l", range(0, 121, 10)), "Knee flexion": ("l_knee_bend", 1, "knee_angle_l", range(0, 131, 10)),
          "Ankle": ("l_foot_bend", -1, "ankle_angle_l", range(-30, 31, 5)), "Elbow flexion": ("l_elbow_bend", 1, "elbow_flex_l", range(0, 101, 10))}


def measure(people, target):
    import torch

    from synthlete.assets import MODEL, mhr_folder
    from synthlete.body.mhr import MHRBody
    from synthlete.generate import asset_folder
    from synthlete.truth.inverse_kinematics import Skeleton
    torch.set_num_threads(2)
    body, out = MHRBody(mhr_folder(asset_folder())), []
    first, last = map(int, people.split("-"))
    for person in range(first, last + 1):
        rng = np.random.default_rng([person, 9])
        shape, identity = body.random_shape(rng, 1., rng.uniform(19, 31), rng.uniform(-1, 1))
        standing = {k: v[0].numpy() for k, v in body.bone_landmarks(shape[None], shape, identity).items()}
        skeleton = Skeleton(asset_folder() / "opensim" / MODEL, standing, {k: v.numpy() for k, v in body.hinge_axes(shape).items()})
        row = {"person": person, "bmi": body.bmi(shape[None], identity)}
        for name, (parameter, sign, angle, values) in JOINTS.items():
            values = np.array(values, float)
            p = shape[None].repeat(len(values), 1)
            p[:, body.index(parameter)[0]] += torch.as_tensor(np.radians(values * sign)).float()
            found = skeleton.angles({k: v.numpy() for k, v in body.bone_landmarks(p, shape, identity).items()}, 30.)["angles"][angle]
            zero = found[list(values).index(0)]
            row[name] = {"imposed": values.tolist(), "error": (found - zero - values).round(3).tolist()}
        out.append(row)
    json.dump(out, open(target, "w"))


def draw(target, files):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = [r for f in files for r in json.load(open(f))]
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.5), dpi=130, sharey=True)
    for ax, name in zip(axes, JOINTS):
        x, e = np.array(rows[0][name]["imposed"]), np.array([r[name]["error"] for r in rows])
        ax.plot(x, e.T, color="#1f6fd6", lw=1.4, alpha=.45)
        ax.axhline(0, color="#9aa5b1", lw=1)
        ax.set_title(name, loc="left", fontsize=12, fontweight="bold", color="#1b2430")
        ax.text(.02, .93, f"largest error {np.abs(e).max():.1f}°", transform=ax.transAxes, fontsize=10, color="#1b2430")
        ax.set_ylim(-5, 5)
        ax.set_xlabel("imposed angle", color="#55616e")
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}°")
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:+.0f}°" if v else "0°")
        ax.grid(axis="y", color="#e3e7ec")
        ax.tick_params(length=0, colors="#55616e")
        for s in ax.spines.values():
            s.set_visible(False)
        print(f"{name:<15} largest {np.abs(e).max():.2f}  mean {np.abs(e).mean():.2f}  ({len(rows)} people)")
    axes[0].set_ylabel("OpenSim minus imposed", color="#55616e")
    fig.tight_layout()
    fig.savefig(target)


if __name__ == "__main__":
    measure(*sys.argv[2:4]) if sys.argv[1] == "measure" else draw(sys.argv[2], sys.argv[3:])
