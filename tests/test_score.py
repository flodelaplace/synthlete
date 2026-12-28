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


def test_a_folder_of_clips_counts_what_is_missing(tmp_path, capsys):
    for name in ("one", "two", "three"):
        (tmp_path / "truth" / name).mkdir(parents=True)
        write(tmp_path / "truth" / name / "angles.mot", T, knee_angle_l=KNEE, knee_angle_r=KNEE)
    (tmp_path / "mine" / "two").mkdir(parents=True)
    write(tmp_path / "mine" / "one.csv", T, knee_angle_l=KNEE + 2, knee_angle_r=KNEE + 4)
    half = T < 2
    write(tmp_path / "mine" / "two" / "angles.mot", T[half], knee_angle_l=KNEE[half], knee_angle_r=KNEE[half])
    r = score.compare_folder(tmp_path / "truth", tmp_path / "mine")
    assert r["clips"] == 2 and r["missing"] == ["three"] and r["partial"] == ["two"]
    assert r["angles"]["knee_angle"]["rmse"] == pytest.approx(1.5, abs=1e-3) and r["angles"]["knee_angle"]["worst"] == pytest.approx(4)
    assert main(["score", str(tmp_path / "truth"), str(tmp_path / "mine")]) == 0
    assert "1 WITHOUT an estimate: three" in capsys.readouterr().out
    assert main(["score", str(tmp_path / "truth"), str(tmp_path)]) == 1
