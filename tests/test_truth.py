"""An angle imposed on the avatar must come back from OpenSim."""
import os
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("opensim")
pytest.importorskip("mhr")
torch = pytest.importorskip("torch")
FOLDER = os.environ.get("SYNTHLETE_ASSETS", str(Path.home() / ".cache" / "synthlete"))
if not (Path(FOLDER) / "opensim").exists():
    pytest.skip("run: synthlete setup", allow_module_level=True)

from synthlete.assets import MODEL, mhr_folder  # noqa: E402
from synthlete.body.mhr import MHRBody  # noqa: E402
from synthlete.truth.inverse_kinematics import Skeleton  # noqa: E402


@pytest.fixture(scope="module", params=[0, 5])
def person(request):
    body = MHRBody(mhr_folder(Path(FOLDER)))
    shape, identity = body.random_shape(np.random.default_rng(request.param), 1., 23., [-1., 1.][request.param > 0])
    standing = {k: v[0].numpy() for k, v in body.bone_landmarks(shape[None], shape, identity).items()}
    return body, shape, identity, Skeleton(Path(FOLDER) / "opensim" / MODEL, standing, {k: v.numpy() for k, v in body.hinge_axes(shape).items()}), standing


def test_standing(person):
    result = person[3].angles({k: v[None] for k, v in person[4].items()}, 30.)
    assert result["landmark_error_mm"].max() < 7
    assert abs(result["angles"]["pelvis_tilt"][0]) < 8 and abs(result["angles"]["knee_angle_r"][0]) < 4


@pytest.mark.parametrize("name,sign,angle,values", [
    ("r_knee_bend", 1, "knee_angle_r", (0, 40, 80, 110)), ("l_upleg_rz", -1, "hip_flexion_l", (0, 40, 80, 110)),
    ("r_foot_bend", -1, "ankle_angle_r", (0, -25, 15, 25)), ("l_elbow_bend", 1, "elbow_flex_l", (0, 30, 60, 90))])
def test_imposed_angle_comes_back(person, name, sign, angle, values):
    body, shape, identity, skeleton, _ = person
    p = shape[None].repeat(len(values), 1)
    p[:, body.index(name)[0]] += torch.as_tensor(np.radians(np.array(values, float) * sign)).float()
    found = skeleton.angles({k: v.numpy() for k, v in body.bone_landmarks(p, shape, identity).items()}, 30.)["angles"]
    assert np.abs(found[angle] - found[angle][0] - np.array(values)).max() < 2
    if name == "r_knee_bend":                       # a bending knee must not make the foot move
        assert np.ptp(found["subtalar_angle_r"]) < 4 and np.ptp(found["ankle_angle_r"]) < 3
