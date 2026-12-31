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
from synthlete.motion import running  # noqa: E402


@pytest.fixture(scope="module")
def body():
    return MHRBody(mhr_folder(asset_folder()))


def clip(index, fps=60, **motion):
    p = params.sample(params.load("running"), 5, index)
    p["motion"].update({"duration": 1.6, **motion})
    p["camera"]["fps"] = fps
    return p


@pytest.mark.parametrize("index", range(6))
def test_feet(body, index):
    """The foot on the ground does not slide, no foot goes through the ground, each foot lands in turn."""
    c = running.run(body, clip(index), seed=index)
    assert c["checks"]["foot_error_mm"] < 8 and c["checks"]["valid"]
    ball = [c["joint_names"].index(f"{s}_ball") for s in "lr"]
    for k, b in enumerate(ball):
        x = c["joints"][:, b].astype(float)
        x[:, 2] += c["speed"] * np.arange(len(x)) / c["fps"]                      # from the runner's axes to the ground
        on = c["stance"][:, k] > 0
        starts = np.flatnonzero(np.diff(np.r_[0, on, 0]) == 1)
        ends = np.flatnonzero(np.diff(np.r_[0, on, 0]) == -1)
        for a, z in zip(starts, ends):
            if a == 0 or z == len(on):                                           # a contact cut by the start or the end of the clip
                continue
            flat = x[a + round(.25 * (z - a)): a + round(.45 * (z - a)) + 1]                      # flat, before the heel rises
            if len(flat) > 1:
                assert np.ptp(flat[:, [0, 2]], axis=0).max() < .008
    strikes = [side for _, side, what in c["events"] if what == "foot_strike"]
    assert len(strikes) >= 3 and all(a != b for a, b in zip(strikes, strikes[1:]))


def test_same_seed_same_runner(body):
    a, b = (running.run(body, clip(2, duration=.5), seed=2)["vertices"] for _ in range(2))
    assert np.array_equal(a, b)


def test_settings_do_what_they_say(body):
    plain = {"cycle_variability": 0., "asymmetry": 0., "overstride": 0., "knee_in": 0., "heel_kick": 1., "speed": 3.3, "cadence": 170, "stance_knee": 44., "push_off": 1., "trunk_lean": 6., "bounce": 1.}
    calm = running.run(body, clip(1, **plain), seed=1)["checks"]
    kick = running.run(body, clip(1, **{**plain, "heel_kick": 1.2}), seed=1)["checks"]
    assert kick["swing_knee_l"] > calm["swing_knee_l"] + 8
    # the knee bends as asked, or more when the leg would otherwise be too short for the step
    bent = running.run(body, clip(1, **{**plain, "stance_knee": 54.}), seed=1)["checks"]
    assert abs(bent["stance_knee_l"] - 54) < 4 and 41 < calm["stance_knee_l"] < bent["stance_knee_l"] - 2
    assert abs(calm["contact_time"] - running.usual_contact(3.3, clip(1)["body"]["height"])) < .01


def test_push_off_and_sway(body):
    """A strong push leaves the foot further behind the hips, and the hips follow the asked sideways movement."""
    plain = {"cycle_variability": 0., "asymmetry": 0., "speed": 3.6, "cadence": 172, "step_width": .04}
    def look(**more):
        c = running.run(body, clip(4, **{**plain, **more}), seed=4)
        hip, ball = c["joint_names"].index("l_upleg"), c["joint_names"].index("l_ball")
        on = c["stance"][:, 0] > 0
        middle = (c["joints"][:, hip] + c["joints"][:, c["joint_names"].index("r_upleg")]) / 2
        return (middle[on, 2] - c["joints"][on, ball, 2]).max(), np.ptp(middle[:, 0]), c["checks"]["valid"]
    small, large = look(push_off=.65, pelvis_sway=.004), look(push_off=1.35, pelvis_sway=.028)
    assert small[2] and large[2]
    assert large[0] > small[0] + .08 and large[1] > small[1] + .03


def test_bounce(body):
    """The body falls at 9.81 m/s2 in the air, and a bouncy runner rises more."""
    t = np.linspace(-.06, .06, 41)
    y = running.vertical(np.pi + 2 * np.pi * t / .36, .36, .22)                              # middle of the flight
    assert abs(np.polyfit(t, y, 2)[0] * 2 + 9.81) < .01
    s = np.linspace(0, 2 * np.pi, 721)
    slope = np.diff(running.vertical(s, .36, .22))
    assert np.abs(np.diff(slope)).max() < 1e-4                                               # no jolt at landing
    plain = {"cycle_variability": 0., "asymmetry": 0., "speed": 3.4, "push_off": 1.}
    flat = running.run(body, clip(3, **plain, bounce=.75, cadence=185), seed=3)
    high = running.run(body, clip(3, **plain, bounce=1.5, cadence=155), seed=3)
    span = [np.ptp((c["joints"][:, c["joint_names"].index("l_upleg"), 1] + c["joints"][:, c["joint_names"].index("r_upleg"), 1]) / 2) for c in (flat, high)]
    assert .035 < span[0] < .07 and .10 < span[1] < .16 and high["checks"]["valid"]


def test_wrong_settings(body):
    for wrong in ({"foot_strike": "toes"}, {"speed": 20}):
        with pytest.raises(ValueError):
            running.run(body, clip(0, **wrong))


@pytest.mark.parametrize("index", [0, 5])
def test_legs_pass_without_going_through_each_other(body, index):
    """Shins and feet of both legs, even when the feet land on one line."""
    c = running.run(body, clip(index, fps=30, step_width=.02, duration=.9), seed=index)
    j, rest = {n: c["rest_joints"][i] for i, n in enumerate(c["joint_names"])}, c["rest"]
    low = rest[:, 1] < j["l_lowleg"][1] - .08
    left, right = np.flatnonzero(low & (rest[:, 0] > 0))[::3], np.flatnonzero(low & (rest[:, 0] < 0))[::3]
    for v in c["vertices"]:
        a, b, z = v[left], v[right], np.linspace(.04, .45, 12)
        for h in z:                                            # at each height, no point of a leg lies inside the other one
            p, q = a[abs(a[:, 1] - h) < .02][:, [0, 2]], b[abs(b[:, 1] - h) < .02][:, [0, 2]]
            if len(p) > 5 and len(q) > 5 and abs(p[:, 1].mean() - q[:, 1].mean()) < .05:
                assert p[:, 0].mean() - q[:, 0].mean() > .07


def test_elbow_can_stay_low(body):
    c = running.run(body, clip(1, fps=30, elbow_flexion=20, duration=.9), seed=1)
    j = {n: c["joints"][:, i] for i, n in enumerate(c["joint_names"])}
    upper, fore = j["l_lowarm"] - j["l_uparm"], j["l_wrist"] - j["l_lowarm"]
    angle = np.degrees(np.arccos((upper * fore).sum(1) / np.linalg.norm(upper, axis=1) / np.linalg.norm(fore, axis=1)))
    assert 8 < angle.mean() < 25


@pytest.mark.parametrize("elbow", [45, 90])
def test_hands_swing_in_front_as_well_as_behind(body, elbow):
    c = running.run(body, clip(2, fps=30, elbow_flexion=elbow, arm_swing=1., duration=.9), seed=2)
    j = {n: c["joints"][:, i] for i, n in enumerate(c["joint_names"])}
    hand = (j["l_wrist"] - j["l_uparm"])[:, 2]
    assert hand.max() > .18 and -.32 < hand.min() < -.02


@pytest.mark.parametrize("speed", [2.5, 5.])
def test_each_arm_swings_with_the_opposite_leg(body, speed):
    c = running.run(body, clip(3, fps=30, speed=speed), seed=3)
    j = {n: c["joints"][:, i, 2] for i, n in enumerate(c["joint_names"])}
    ahead = {s: (j[f"{s}_lowarm"] - j[f"{s}_uparm"], j[f"{s}_lowleg"] - j[f"{s}_upleg"]) for s in "lr"}      # elbow, knee
    for s, other in ("lr", "rl"):
        assert np.corrcoef(ahead[s][0], ahead[other][1])[0, 1] > .7
        assert np.corrcoef(ahead[s][0], ahead[s][1])[0, 1] < -.7


def test_pelvis_drops_on_the_side_of_the_swinging_leg_and_tips_twice_a_stride(body):
    c = running.run(body, clip(3, fps=60, speed=3.3, pelvic_drop=7, pelvis_tilt_range=9, asymmetry=0., cycle_variability=0.), seed=3)
    m, t = c["truth"]["landmarks"], np.arange(len(c["joints"])) / 60
    side = np.degrees(np.arctan2(m["LASI"][:, 1] - m["RASI"][:, 1], np.linalg.norm((m["LASI"] - m["RASI"])[:, [0, 2]], axis=1)))
    early = [side[np.argmin(abs(t - at - .06))] * (1 if leg[0] == "l" else -1) for at, leg, what in c["events"] if what == "foot_strike" and 0 < at < t[-1] - .1]
    assert np.mean(early) > 3                                  # the hip above the foot on the ground is the higher one
    v = m["RASI"] + m["LASI"] - m["RPSI"] - m["LPSI"]
    tilt = np.degrees(np.arcsin(v[:, 1] / np.linalg.norm(v, axis=1)))
    assert 6 < np.ptp(tilt) < 13
