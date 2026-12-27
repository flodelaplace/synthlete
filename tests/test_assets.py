import io
import urllib.error
import zipfile

import pytest

from synthlete import assets


def _server(monkeypatch, answers):
    calls = []

    def reply(request, timeout):
        calls.append(request.full_url)
        a = answers[len(calls) - 1]
        if isinstance(a, int):
            raise urllib.error.HTTPError(request.full_url, a, "no", {}, None)
        if isinstance(a, Exception):
            raise a
        return io.BytesIO(a)
    monkeypatch.setattr(assets.urllib.request, "urlopen", reply)
    monkeypatch.setattr(assets.time, "sleep", lambda s: None)
    return calls


def test_a_busy_server_is_asked_again(monkeypatch, tmp_path):
    calls = _server(monkeypatch, [503, urllib.error.URLError("cut"), b"bone"])
    assets._fetch("http://x/a.vtp", tmp_path / "a.vtp")
    assert (tmp_path / "a.vtp").read_bytes() == b"bone" and len(calls) == 3


def test_a_missing_file_stops_at_once(monkeypatch, tmp_path):
    calls = _server(monkeypatch, [404])
    with pytest.raises(urllib.error.HTTPError):
        assets._fetch("http://x/a.vtp", tmp_path / "a.vtp")
    assert len(calls) == 1 and not list(tmp_path.iterdir())


def test_it_gives_up_in_the_end(monkeypatch, tmp_path):
    calls = _server(monkeypatch, [503] * 9)
    with pytest.raises(urllib.error.HTTPError):
        assets._fetch("http://x/a.vtp", tmp_path / "a.vtp")
    assert len(calls) == 5


def test_the_body_model_is_asked_again(monkeypatch, tmp_path):
    codes = [1, 0]
    monkeypatch.setattr(assets, "missing", lambda folder: ["body model"])
    monkeypatch.setattr(assets.time, "sleep", lambda s: None)
    monkeypatch.setattr(assets.subprocess, "run", lambda command: type("Done", (), {"returncode": codes.pop(0)}))
    assets.setup(tmp_path, say=lambda text: None)
    assert codes == []
    codes += [1, 1, 1]
    with pytest.raises(RuntimeError, match="setup again"):
        assets.setup(tmp_path, say=lambda text: None)


def test_the_archive_helps_when_github_is_busy(monkeypatch, tmp_path):
    packed, top = io.BytesIO(), f"opensim-models-{assets._COMMIT}"
    with zipfile.ZipFile(packed, "w") as z:
        z.writestr(f"{top}/Models/Rajagopal/{assets.MODEL}", "<mesh_file>femur.vtp</mesh_file>")
        z.writestr(f"{top}/Geometry/femur.vtp", "bone")
    monkeypatch.setattr(assets, "missing", lambda folder: ["OpenSim model"])
    _server(monkeypatch, [503] * 5 + [packed.getvalue()])
    assets.setup(tmp_path, say=lambda text: None)
    assert (tmp_path / "opensim" / "Geometry" / "femur.vtp").read_bytes() == b"bone"
    assert not list(tmp_path.rglob("*.part"))
