"""Needs torch, mhr and the MHR assets: set SYNTHLETE_ASSETS to the folder that holds rig.npz and lod1.npz."""
import os

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("mhr")
ASSETS = os.environ.get("SYNTHLETE_ASSETS")
if not ASSETS:
    pytest.skip("SYNTHLETE_ASSETS is not set", allow_module_level=True)

from synthlete import params  # noqa: E402
from synthlete.body.mhr import MHRBody  # noqa: E402
from synthlete.motion import cycling  # noqa: E402


@pytest.fixture(scope="module")
def body():
    return MHRBody(ASSETS)


def clip(index, **motion):
    p = params.sample(params.load("cycling"), 11, index)
    p["motion"].update(duration=2, **motion)
    p["camera"]["fps"] = 30
    return p


@pytest.mark.parametrize("index", range(5))
def test_rider_holds_the_bike(body, index):
    c = cycling.ride(body, clip(index), seed=index)["checks"]
    assert c["pedal_error_mm"] < 5 and c["hand_error_mm"] < 2


@pytest.mark.parametrize("index", range(5))
def test_requested_angles_are_reached(body, index):
    p = clip(index, cycle_variability=0.)
    c = cycling.ride(body, p, seed=index)["checks"]
    for name, tolerance in (("knee_flexion_bottom", 3.5), ("trunk_angle", 1), ("elbow_flexion", 1)):
        assert c[name] == pytest.approx(p["bike"][name], abs=tolerance)


def test_height_and_repeatability(body):
    p = clip(0)
    a, b = cycling.ride(body, p, seed=4), cycling.ride(body, p, seed=4)
    assert np.abs(a["joints"] - b["joints"]).max() < 1e-4
    assert np.abs(a["joints"] - cycling.ride(body, p, seed=5)["joints"][: len(a["joints"])]).max() > 1e-3


def test_higher_saddle_when_the_knee_is_straighter(body):
    heights = []
    for flexion in (25, 35, 45):
        p = clip(0, cycle_variability=0.)
        p["bike"]["knee_flexion_bottom"] = flexion
        heights.append(cycling.ride(body, p, seed=0)["checks"]["saddle_height"])
    assert heights[0] > heights[1] > heights[2]
