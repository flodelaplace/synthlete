import numpy as np
import pytest

from synthlete import score
from synthlete.cli import main


def write(path, t, degrees=True, **cols):
    k = 1 if degrees else np.pi / 180
    names = ["time", *cols]
    rows = np.column_stack([t, *[np.asarray(v) * k for v in cols.values()]])
    sep = "," if path.suffix == ".csv" else "\t"
    head = "" if path.suffix == ".csv" else f"angles\nversion=1\ninDegrees={'yes' if degrees else 'no'}\nendheader\n"
    path.write_text(head + sep.join(names) + "\n" + "\n".join(sep.join(f"{x:.9f}" for x in r) for r in rows))
    return path


T = np.arange(0, 4, 1 / 60)
KNEE = 60 + 40 * np.sin(2 * np.pi * 1.4 * T)


def test_identical(tmp_path):
    r = score.compare(write(tmp_path / "a.mot", T, knee=KNEE), write(tmp_path / "b.csv", T, knee=KNEE))["knee"]
    assert r["rmse"] < 1e-6 and r["coverage"] == 1


def test_constant_offset(tmp_path):
    r = score.compare(write(tmp_path / "a.mot", T, knee=KNEE), write(tmp_path / "b.mot", T, knee=KNEE + 5))["knee"]
    assert r["rmse"] == pytest.approx(5) and r["offset"] == pytest.approx(5) and r["rmse_without_offset"] == pytest.approx(0, abs=1e-6)


def test_radians_other_rate_and_partial_cover(tmp_path):
    t = np.arange(1, 3, 1 / 240)
    e = write(tmp_path / "b.mot", t, degrees=False, knee=60 + 40 * np.sin(2 * np.pi * 1.4 * t))
    r = score.compare(write(tmp_path / "a.mot", T, knee=KNEE), e)["knee"]
    assert r["rmse"] < 0.05 and 0.45 < r["coverage"] < 0.55


def test_wrap_around_180(tmp_path):
    g = 175 + 10 * np.sin(T)
    r = score.compare(write(tmp_path / "a.mot", T, rot=g), write(tmp_path / "b.mot", T, rot=(g + 2 + 180) % 360 - 180))["rot"]
    assert r["rmse"] == pytest.approx(2, abs=1e-6)


def test_positions_are_not_scored(tmp_path):
    f = write(tmp_path / "a.mot", T, knee=KNEE, pelvis_tx=T)
    assert set(score.compare(f, f)) == {"knee"}


def test_errors_are_reported(tmp_path, capsys):
    a, b = write(tmp_path / "a.mot", T, knee=KNEE), write(tmp_path / "b.mot", T, hip=KNEE)
    assert main(["score", str(a), str(b)]) == 1
    assert "same name" in capsys.readouterr().err


def test_cli(tmp_path, capsys):
    a = write(tmp_path / "a.mot", T, knee=KNEE)
    assert main(["score", str(a), str(a)]) == 0 and main(["doctor"]) == 0 and main(["sample", "running", "-n", "2"]) == 0
    assert "knee" in capsys.readouterr().out
