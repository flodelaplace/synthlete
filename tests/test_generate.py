import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer

import numpy as np
import pytest

from synthlete import generate, params
from synthlete.ui import describe, server


@pytest.mark.parametrize("kind", ["tripod", "handheld", "car", "roadside", "drone"])
def test_camera(kind):
    c = generate.camera_path({"type": kind, "side": "right", "azimuth": 60}, 90, 1280, 720, 3, speed=9.)
    r = np.array(c["camera_path"]["rotation"])
    assert np.allclose(r @ r.transpose(0, 2, 1), np.eye(3), atol=1e-9) and np.allclose(np.linalg.det(r), 1)
    athlete = generate.project(np.tile([[0., .9, 0.]], (90, 1, 1)), c)
    assert np.abs(athlete[:, 0] - [640, 360]).max() < 130                          # stays in the middle
    up = generate.project(np.tile([[[0., .5, 0.], [0., 1.4, 0.]]], (90, 1, 1)), c)
    assert (up[:, 0, 1] > up[:, 1, 1]).all()                                       # y goes down in a picture
    moved = np.ptp(np.array(c["camera_path"]["position"]), axis=0).max()
    assert (moved == 0) == (kind == "tripod")
    if kind == "roadside":
        assert moved == pytest.approx(9 * 89 / 30, rel=.05)


def test_a_long_pass_is_filmed_from_further_away():
    near = {**generate.CAMERA, "type": "roadside", "distance": 4., "field_of_view": 65.}
    far = generate.step_back(near, 4., 8.)
    body = np.tile([[0., .1, 0.], [0., 1.7, 0.]], (240, 1, 1))
    size = [np.ptp(generate.project(body, generate.camera_path(c, 240, 1280, 720, 3, speed=4.))[:, :, 1], axis=1) for c in (near, far)]
    assert size[1].min() > 1.4 * size[0].min() and size[1].max() == pytest.approx(size[0].max(), rel=.12)
    assert generate.step_back(near, 2., 2.) == near


def test_road_cameras_indoors_are_handheld():
    a, b = (generate.camera_path({"type": k}, 30, 640, 360, 1) for k in ("car", "handheld"))
    assert a == b
    with pytest.raises(ValueError):
        generate.camera_path({"type": "helicopter"}, 30, 640, 360, 1)


def test_page_knows_every_setting_of_the_config():
    known = set(describe.CYCLING) | set(describe.CHOICES)
    config = params.load("cycling")
    assert {(g, k) for g, values in config.items() if isinstance(values, dict) for k in values} <= known
    for i in range(30):
        s = params.sample(config, 0, i)
        for (g, k), (_, _, low, high, *_) in describe.CYCLING.items():
            if k in s[g]:
                assert low <= s[g][k] <= high, (g, k)
        for (g, k), (_, options) in describe.CHOICES.items():
            if k in s[g]:
                assert s[g][k] in options, (g, k)


def test_server(tmp_path):
    web = ThreadingHTTPServer(("127.0.0.1", 0), None)
    port = web.server_address[1]
    web.RequestHandlerClass = server.handler(server.Studio(tmp_path), port)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def ask(path, host=None, data=None, kind="application/json"):
        q = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers={"Content-Type": kind, **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(q) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    (tmp_path.parent / "secret").write_text("x")
    clip = tmp_path / "a_1"
    clip.mkdir()
    (clip / "angles.mot").write_text("0123456789")
    assert ask("/")[0] == 200 and json.loads(ask("/api/settings")[1])["config"]["sport"] == "cycling"
    running = json.loads(ask("/api/settings?sport=running")[1])
    keys = {(g["group"], r["key"]) for g in running["groups"] for r in g["rows"]}
    assert ("motion", "push_off") in keys and ("look", "helmet") not in keys and ask("/api/settings?sport=chess")[0] == 404
    assert ask("/clips/a_1/angles.mot") == (200, b"0123456789")
    assert ask("/clips/../secret")[0] == 404 and ask("/clips/a_1/other")[0] == 404
    assert ask("/", host="example.com")[0] == 403                                  # another site must not reach it
    (clip / "calibration").mkdir()
    (clip / "calibration" / "Calib.toml").write_text("x")
    assert zipfile.ZipFile(io.BytesIO(ask("/clips/a_1/calibration.zip")[1])).namelist() == ["calibration/Calib.toml"]
    crowd = params.load("cycling") | {"cameras": [{"azimuth": 0}]}
    assert ask("/api/generate", data=json.dumps({"config": crowd, "seed": 1, "count": 1, "quality": "preview"}).encode())[0] == 400
    body = json.dumps({"config": params.load("cycling"), "seed": 1, "count": 1, "quality": "best"}).encode()
    assert ask("/api/generate", data=body, kind="text/plain")[0] == 403 and ask("/api/generate", data=body)[0] == 400
    drawn = json.loads(ask("/api/draw", data=json.dumps({"config": params.load("cycling"), "seed": 4}).encode())[1])
    assert drawn == json.loads(json.dumps(params.sample(params.load("cycling"), 4, 0)))
    web.shutdown()


def test_saved_settings_make_the_same_athlete_again(tmp_path):
    config = params.set_value(params.load("running"), "camera.azimuth", {"each": [50, 80]})
    (tmp_path / "one.yaml").write_text(server.saved(config, 7, 1))
    again = params.load(str(tmp_path / "one.yaml"))
    assert "--seed 7" in server.saved(config, 7, 1) and params.grid(again) == {"camera.azimuth": [50, 80]}
    assert [s for _, _, s, _ in params.batch(again, 1, 7)] == [s for _, _, s, _ in params.batch(config, 1, 7)]
    assert "uniform" in server.saved(config, 7, 3)


def test_the_camera_steps_back_for_raised_arms():
    c = {**generate.CAMERA, "field_of_view": 58., "distance": 3.4}
    assert generate.frame(c, 1.9, 1280, 720) == (c, .93)
    back, aim = generate.frame(c, 2.45, 1280, 720)
    path = generate.camera_path(back, 1, 1280, 720, 0, aim=aim)
    high = generate.project(np.array([[[0., 2.45, 0.], [0., 0., 0.]]]), path)[0]
    assert type(back["distance"]) is float and back["distance"] > 3.4       # numpy numbers cannot be written in settings.yaml
    assert ((high > 0) & (high < [1280, 720])).all()
