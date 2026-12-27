import json

import numpy as np
import pytest

from synthlete import cameras, generate, params


def rig(asked, seed=1):
    out = []
    for c in cameras.expand({"cameras": asked}, generate.CAMERA, seed):
        still = generate.camera_path(c, 1, 1280, 720, seed)
        out.append({"name": c["name"], "delay": c["delay"], "camera_matrix": still["camera_matrix"], **{k: still["camera_path"][k][0] for k in ("position", "rotation")}})
    return out


def test_ring_goes_all_around():
    ring = cameras.expand({"cameras": {"count": 4, "distance": 3.}}, generate.CAMERA, 0)
    assert [c["azimuth"] for c in ring] == [45, 135, -135, -45] and {c["delay"] for c in ring} == {0}
    place = np.array([c["position"] for c in rig({"count": 4, "distance": 3.})])
    assert (np.sign(place[:, [0, 2]]) == [[1, 1], [1, -1], [-1, -1], [-1, 1]]).all()


def test_clock_starts_with_the_first_camera():
    late = [c["delay"] for c in cameras.expand({"cameras": {"count": 6, "desync": .4}}, generate.CAMERA, 3)]
    assert min(late) == 0 and .1 < max(late) <= .4
    assert late == [c["delay"] for c in cameras.expand({"cameras": {"count": 6, "desync": .4}}, generate.CAMERA, 3)]
    two = cameras.expand({"cameras": [{"azimuth": 0, "delay": .5}, {"azimuth": 90, "delay": .2}]}, generate.CAMERA, 0)
    assert [c["delay"] for c in two] == [.3, 0]


@pytest.mark.parametrize("bad", [{"count": 1}, {"count": 4, "speed": 2}, [{"azimuth": 0}], [{"azimuth": 0}, {"azimut": 3}], [{"name": "a b"}, {}], [{"name": "a"}, {"name": "a"}], [{"distance": 90}, {}], [{"delay": 0}, {"delay": 9}]])
def test_wrong_cameras_are_refused(bad):
    with pytest.raises(ValueError):
        cameras.expand({"cameras": bad}, generate.CAMERA, 0)


def test_every_file_projects_like_the_renderer(tmp_path):
    views = rig({"count": 5, "first": 0})
    cameras.write(tmp_path, views, 1280, 720, 30.)
    here = np.random.default_rng(0).uniform([-.4, .1, -.5], [.4, 1.7, .6], (20, 3))
    lab = here @ cameras.LAB.T
    assert np.allclose(lab[:, [1, 2, 0]], np.stack([here[:, 2], here[:, 1], -here[:, 0]], 1))      # Z-up to Y-up as in Pose2Sim gives the axes of markers.trc
    for view, c in zip(views, json.loads((tmp_path / "cameras.json").read_text())["cameras"]):
        truth = generate.project(here[None], {"camera_matrix": view["camera_matrix"], "camera_path": {"position": [view["position"]], "rotation": [view["rotation"]]}})[0]
        p = np.array(c["projection"]) @ np.c_[lab, np.ones(20)].T
        assert np.allclose((p[:2] / p[2]).T, truth, atol=1e-6)


def test_files_read_back_with_opencv(tmp_path):
    cv2 = pytest.importorskip("cv2")
    views = rig({"count": 4, "first": 0, "desync": .2})
    cameras.write(tmp_path, views, 1280, 720, 30.)
    intri, extri = (cv2.FileStorage(str(tmp_path / "easymocap" / f), cv2.FILE_STORAGE_READ) for f in ("intri.yml", "extri.yml"))
    for c in cameras.calibration(views, 1280, 720):
        assert np.allclose(intri.getNode(f"K_{c['name']}").mat(), c["K"])
        assert np.allclose(cv2.Rodrigues(extri.getNode(f"R_{c['name']}").mat())[0], c["R"], atol=1e-8)
        assert np.allclose(extri.getNode(f"Rot_{c['name']}").mat(), c["R"]) and np.allclose(extri.getNode(f"T_{c['name']}").mat()[:, 0], c["t"])


def test_instants_between_pictures():
    t = np.arange(40) / 30
    wave = lambda t: np.sin(2 * np.pi * 1.7 * t)
    at = np.arange(30) + 3.4
    assert np.abs(cameras.between(wave(t), at) - wave(at / 30)).max() < 3e-3
    assert np.array_equal(cameras.between(wave(t), np.arange(5) + 2), wave(t)[2:7])


def test_grid():
    c = params.load("cycling")
    c = params.set_value(c, "camera.azimuth", {"each": [30, 60, 90]})
    c = params.set_value(c, "look.scene", {"each": ["gym", "home"]})
    clips = list(params.batch(c, 2, seed=4))
    assert len(clips) == 12 and len({name for name, *_ in clips}) == 12
    first = [s for _, i, s, _ in clips if i == 0]
    assert {(s["camera"]["azimuth"], s["look"]["scene"]) for s in first} == {(a, b) for a in (30, 60, 90) for b in ("gym", "home")}
    assert len({str(s["body"]) for s in first}) == 1 and str(clips[0][2]["body"]) != str(clips[-1][2]["body"])
    assert params.parse_values("camera.azimuth=30:90:20") == ("camera.azimuth", [30, 50, 70, 90])
    assert params.parse_values("look.helmet=true,false") == ("look.helmet", [True, False])
