"""Needs torch, mhr and the body model (synthlete setup)."""

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("mhr")

from synthlete.assets import mhr_folder  # noqa: E402
from synthlete.generate import asset_folder  # noqa: E402

if not (mhr_folder(asset_folder()) / "rig.npz").exists():
    pytest.skip("run: synthlete setup", allow_module_level=True)

from synthlete import params  # noqa: E402
from synthlete.body.mhr import MHRBody  # noqa: E402
from synthlete.motion import squat  # noqa: E402

KINDS = ["squat", "squat_overhead", "squat_barbell", "squat_single_leg"]


@pytest.fixture(scope="module")
def body():
    return MHRBody(mhr_folder(asset_folder()))


def clip(name, index, **motion):
    p = params.sample(params.load(name), 11, index)
    p["motion"].update(duration=3, **motion)
    p["camera"]["fps"] = 15
    return p


def pelvis_tilt(made):
    """Forward tilt of the pelvis, from the back to the front of the iliac spines, degrees."""
    m = made["truth"]["landmarks"]
    v = m["RASI"] + m["LASI"] - m["RPSI"] - m["LPSI"]
    return -np.degrees(np.arcsin(v[:, 1] / np.linalg.norm(v, axis=1)))


@pytest.mark.parametrize("name", KINDS)
def test_most_draws_are_valid(body, name):
    good = 0
    for i in range(6):
        p = clip(name, i)
        made = squat.squat(body, p, seed=i)
        c = made["checks"]
        assert c["foot_error_mm"] < 15 and made["vertices"][:, :, 1].min() > -.01
        good += c["valid"]
    assert good >= 5


@pytest.mark.parametrize("name", KINDS)
def test_requested_angles_are_reached(body, name):
    p = clip(name, 1, cycle_variability=0., asymmetry=0., fatigue=0, pause=.4, heel_rise=0, depth=80, trunk_lean=32)
    c = squat.squat(body, p, seed=1)["checks"]
    assert c["knee_flexion_max"] == pytest.approx(80, abs=4) and c["trunk_lean_max"] == pytest.approx(32, abs=5)


def test_the_foot_on_the_ground_does_not_move(body):
    for leg, support in (("left", 0), ("right", 1)):
        made = squat.squat(body, clip("squat_single_leg", 2, leg=leg, heel_rise=0), seed=2)
        ankle = made["joints"][:, made["joint_names"].index(f"{'lr'[support]}_talocrural")]
        other = made["joints"][:, made["joint_names"].index(f"{'rl'[support]}_talocrural")]
        assert np.abs(ankle - ankle[0]).max() < .008 and other[:, 1].min() > ankle[:, 1].max() + .04
        assert made["stance"][:, support].all() and not made["stance"][:, 1 - support].any()


def test_knees_in_and_heavier_bar(body):
    calm = dict(cycle_variability=0., asymmetry=0.)
    gap = []
    for much in (0., .04):
        made = squat.squat(body, clip("squat", 0, knees_in=much, **calm), seed=0)
        k = made["joints"][:, [made["joint_names"].index(f"{c}_lowleg") for c in "lr"]]
        gap.append(np.abs(k[:, 0, 0] - k[:, 1, 0]).min() if much else np.abs(k[:, 0, 0] - k[:, 1, 0]).max())
    assert gap[0] > gap[1] + .04
    hips = []
    for load in (20, 120):
        made = squat.squat(body, clip("squat_barbell", 0, load=load, **calm), seed=0)
        hips.append(made["joints"][:, [made["joint_names"].index(f"{c}_upleg") for c in "lr"], 2].min())
    assert abs(hips[1] - hips[0]) > .01


def test_same_seed_same_squat_and_events(body):
    p = clip("squat", 3)
    a, b = squat.squat(body, p, seed=4), squat.squat(body, p, seed=4)
    assert np.abs(a["joints"] - b["joints"]).max() < 2e-3
    lowest = [when for when, _, what in a["events"] if what == "lowest_point"]
    hips = a["joints"][:, a["joint_names"].index("l_upleg"), 1]
    assert lowest and abs(np.argmin(hips[: int((lowest[0] + 1) * 15)]) / 15 - lowest[0]) < .3


def test_wrong_kind(body):
    with pytest.raises(ValueError):
        squat.squat(body, clip("squat", 0, kind="sumo"), seed=0)


def test_raised_arms_are_followed_by_opensim(body):
    """The solver used to stay locked with the arms down, and the shoulder that rises used to pull on the arm and the trunk."""
    from synthlete.assets import MODEL
    from synthlete.truth.inverse_kinematics import Skeleton
    truth = squat.squat(body, clip("squat_overhead", 0, arm_drop=0), seed=0)["truth"]
    found = Skeleton(asset_folder() / "opensim" / MODEL, truth["standing"], truth["axes"]).angles(truth["landmarks"], 15.)
    assert found["landmark_error_mm"].mean() < 10 and found["landmark_error_mm"].max() < 40
    for side in "lr":
        assert (found["angles"][f"arm_flex_{side}"] > 140).all() and (found["angles"][f"elbow_flex_{side}"] < 40).all()


def test_photo_shows_the_lowest_point(tmp_path, monkeypatch):
    from synthlete import generate
    asked = []
    monkeypatch.setattr(generate, "render", lambda folder, xray, pictures: asked.append(pictures[0]))
    generate.photo(params.sample(params.load("squat"), 5, 0), tmp_path, seed=1)
    top = np.load(tmp_path / "clip.npz")["vertices"][..., 1].max(1)
    assert asked == [int(top.argmin())] and top[0] - top.min() > .25


def test_pelvis_and_back_share_the_lean(body):
    change = []
    for rounding in (0, 20):
        made = squat.squat(body, clip("squat", 2, depth=105, trunk_lean=38, back_rounding=rounding), seed=2)
        tilt = pelvis_tilt(made)
        change.append(tilt.max() - tilt[0])
    assert 10 < change[1] < 28 and change[0] > change[1] + 8
