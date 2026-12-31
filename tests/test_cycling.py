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
from synthlete.motion import cycling  # noqa: E402


@pytest.fixture(scope="module")
def body():
    return MHRBody(mhr_folder(asset_folder()))


def clip(index, **motion):
    p = params.sample(params.load("cycling"), 11, index)
    p["motion"].update(duration=2, **motion)
    p["camera"]["fps"] = 30
    return p


def pelvis_tilt(made):
    """Forward tilt of the pelvis, from the back to the front of the iliac spines, degrees."""
    m = made["truth"]["landmarks"]
    v = m["RASI"] + m["LASI"] - m["RPSI"] - m["LPSI"]
    return -np.degrees(np.arcsin(v[:, 1] / np.linalg.norm(v, axis=1)))


@pytest.mark.parametrize("index", range(5))
def test_rider_holds_the_bike(body, index):
    c = cycling.ride(body, clip(index), seed=index)["checks"]
    assert c["hand_error_mm"] < 2 and c["pedal_error_mm"] < 15
    assert c["valid"] == (c["pedal_error_mm"] < 8 and c["knee_flexion_min"] > 5)


def test_most_draws_are_valid(body):
    assert sum(cycling.ride(body, clip(i), seed=i)["checks"]["valid"] for i in range(20, 28)) >= 6


@pytest.mark.parametrize("index", range(5))
def test_requested_angles_are_reached(body, index):
    p = clip(index, cycle_variability=0., asymmetry=0., fatigue=0)
    c = cycling.ride(body, p, seed=index)["checks"]
    for name, tolerance in (("knee_flexion_min", 1.5), ("trunk_angle", 1), ("elbow_flexion", 1)):
        assert c[name] == pytest.approx(p["bike"][name], abs=tolerance)
    for side in "lr":
        assert c[f"ankle_range_{side}"] == pytest.approx(p["motion"]["ankle_range"], abs=4)


def test_height_and_repeatability(body):
    p = clip(0)
    a, b = cycling.ride(body, p, seed=4), cycling.ride(body, p, seed=4)
    assert np.abs(a["joints"] - b["joints"]).max() < 2e-3
    assert np.abs(a["joints"] - cycling.ride(body, p, seed=5)["joints"][: len(a["joints"])]).max() > 1e-3


def test_higher_saddle_when_the_knee_is_straighter(body):
    heights = []
    for flexion in (25, 35, 45):
        p = clip(0, cycle_variability=0.)
        p["bike"]["knee_flexion_min"] = flexion
        heights.append(cycling.ride(body, p, seed=0)["checks"]["saddle_height"])
    assert heights[0] > heights[1] > heights[2]


def still(**motion):
    p = clip(0, **{"cycle_variability": 0., "asymmetry": 0., "knee_sway": 0., "knee_out": 0., "fatigue": 0, "pelvis_rock": 0., **motion})
    p["bike"].update(knee_flexion_min=34, trunk_angle=45, elbow_flexion=25)
    return p


@pytest.mark.parametrize("name,low,high,check,gain", [
    ("ankle_range", 18, 32, "ankle_range_l", 11), ("knee_sway", 0, .02, "knee_side_range_mm_l", 20), ("knee_out", 0, .03, "knee_side_mean_mm_l", 20)])
def test_each_setting_does_what_it_says(body, name, low, high, check, gain):
    a, b = (cycling.ride(body, still(**{name: v}), seed=0)["checks"] for v in (low, high))
    assert b[check] - a[check] > gain


def test_asymmetry(body):
    gap = []
    for a in (0., 1.5):
        c = cycling.ride(body, still(asymmetry=a), seed=3)["checks"]
        gap.append(abs(c["ankle_range_l"] - c["ankle_range_r"]) + abs(c["knee_side_mean_mm_l"] - c["knee_side_mean_mm_r"]))
    assert gap[0] < 1 and gap[1] > gap[0] + 2


@pytest.mark.parametrize("bmi", [19, 24, 31])
def test_build(body, bmi):
    shape, identity = body.random_shape(np.random.default_rng(bmi), 1., bmi)
    assert body.bmi(shape[None], identity) == pytest.approx(bmi, abs=.3)


def test_figure(body):
    """Same build, other silhouette: wider hips against the shoulders for a woman."""
    ratio = []
    for figure in (-1., 1.):
        shape, identity = body.random_shape(np.random.default_rng(1), 0., 23., figure)
        v = body.vertices(shape[None], identity)[0].numpy()
        k = body.fk(shape[None])[0].numpy()
        hip = k[body.joint("l_upleg")[0], 1]
        near = np.abs(v[:, 1] - hip) < .03
        ratio.append(np.ptp(v[near & (np.abs(v[:, 0]) < .3)][:, 0]))
    assert ratio[1] > ratio[0] + .01


def drawn(name, index, **motion):
    p = params.sample(params.load(name), 11, index)
    p["motion"].update(duration=2, **motion)
    p["camera"]["fps"] = 30
    return p


@pytest.mark.parametrize("index", range(4))
def test_time_trial_position(body, index):
    p = drawn("cycling_aero", index)
    clip = cycling.ride(body, p, seed=index)
    c = clip["checks"]
    # pads cannot go below the front of a real frame: there, a small rider sits higher than asked
    lowest = c["bike"]["pads_above_bar"] < .035
    assert c["valid"] and -2.5 < c["trunk_angle"] - p["bike"]["trunk_angle"] < (12 if lowest else 3.5)
    assert c["elbow_flexion"] == pytest.approx(p["bike"]["elbow_flexion"], abs=5)      # it also depends on where the pads are
    elbows = clip["joints"][:, [clip["joint_names"].index(f"{s}_lowarm") for s in "lr"]]
    assert np.abs(elbows - elbows.mean(0)).max() < .008                      # they stay on the pads


@pytest.mark.parametrize("index", range(4))
def test_out_of_the_saddle(body, index):
    p = drawn("cycling_standing", index)
    p["look"]["scene"] = "road"
    clip = cycling.ride(body, p, seed=index)
    hips = clip["joints"][:, [clip["joint_names"].index(f"{s}_upleg") for s in "lr"]].mean(1)
    assert clip["checks"]["valid"] and hips[:, 2].min() > clip["saddle"][2] + .05
    assert np.degrees(np.abs(clip["bike_lean"]).max()) == pytest.approx(p["motion"]["bike_lean"], rel=.4)
    p["look"]["scene"] = "gym"
    assert np.abs(cycling.ride(body, p, seed=index)["bike_lean"]).max() == 0      # a home trainer does not lean


def test_nobody_stands_on_the_pads(body):
    with pytest.raises(ValueError):
        cycling.ride(body, drawn("cycling_aero", 0, standing=True), seed=0)


@pytest.mark.parametrize("kind", ["cycling", "cycling_aero", "cycling_standing"])
@pytest.mark.parametrize("height", [1.56, 1.92])
def test_the_bike_fits_the_rider(body, kind, height):
    p = params.sample(params.load(kind), 5, 1)
    p["body"]["height"], p["motion"]["duration"] = height, 2
    c = cycling.ride(body, p, seed=1)
    m, crank = c["checks"]["bike"], c["settings"]["bike"]["crank_length"]
    assert c["checks"]["odd_bike"] == []
    assert .96 < m["wheelbase"] < 1.05 and -.09 < m["bar_below_saddle"] < .26
    assert crank <= .1675 if height < 1.6 else crank >= .1725


@pytest.mark.parametrize("sport, low, high", [("cycling", 12, 42), ("cycling_aero", 25, 55), ("cycling_standing", 10, 40)])
def test_the_back_rounds_and_the_pelvis_does_not_take_all_the_lean(body, sport, low, high):
    tilt = []
    for rounding in (30, 45):
        p = params.sample(params.load(sport), 11, 1)
        p["motion"].update(duration=.7)
        p["bike"]["back_rounding"] = rounding
        p["camera"]["fps"] = 10
        tilt.append(pelvis_tilt(cycling.ride(body, p, seed=1)).mean())
    assert low < tilt[1] < high and tilt[0] > tilt[1] + 4
