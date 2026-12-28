import copy

import pytest

from synthlete import params


@pytest.mark.parametrize("sport", ["cycling", "running"])
def test_same_seed_same_values(sport):
    c = params.load(sport)
    before = copy.deepcopy(c)
    assert params.sample(c, 3, 7) == params.sample(c, 3, 7)
    assert params.sample(c, 3, 7) != params.sample(c, 3, 8)
    assert params.sample(c, 3, 7) != params.sample(c, 4, 7)
    assert c == before


def test_ranges_are_respected():
    c = params.load("cycling")
    values = [params.sample(c, 0, i)["motion"]["cadence"] for i in range(300)]
    assert min(values) >= 60 and max(values) <= 105 and max(values) - min(values) > 35


def test_fixing_one_parameter_keeps_the_others():
    c = params.load("cycling")
    a, b = params.sample(c, 1), params.sample(params.set_value(c, "motion.cadence", 90), 1)
    assert b["motion"].pop("cadence") == 90
    a["motion"].pop("cadence")
    assert a == b


def test_sweep_changes_one_thing():
    c = params.load("cycling")
    clips = params.sweep(c, "look.skin", ["light", "dark"], seed=5)
    assert [x["look"].pop("skin") for x in clips] == ["light", "dark"]
    assert clips[0] == clips[1]


@pytest.mark.parametrize("bad", [{"uniform": [2, 1]}, {"uniform": [1]}, {"choice": []}, {"uniform": [0, 1], "choice": [1]}, {"uniform": [0, 1], "mx": 3}])
def test_bad_values_are_refused(bad):
    with pytest.raises(ValueError):
        params.sample({"x": bad})


def test_typo_in_path_is_refused():
    with pytest.raises(KeyError):
        params.sweep(params.load("cycling"), "motion.cadense", [80])


def test_typos_are_refused():
    from synthlete.ui.describe import check
    for sport in params.sports():
        check(params.load(sport))
        check(params.sample(params.load(sport), 5, 2))
    for bad, words in (({"look": {"outfit": "blue"}}, "long_sleeves"), ({"look": {"skn": "dark"}}, "look.skin"), ({"camera": {"type": {"choice": ["tripod", "rocket"]}}}, "rocket"),
                       ({"look": {"hair": {"each": ["bob", "mohawk"]}}}, "mohawk"), ({"look": "track"}, "several settings"), ({"motion": {"bounc": 1}}, "motion.bounce")):
        with pytest.raises(ValueError, match=words):
            check(bad)


def test_sweep_a_setting_that_is_not_in_the_file(tmp_path):
    from types import SimpleNamespace
    from synthlete.cli import _draws
    f = tmp_path / "small.yaml"
    f.write_text("sport: running\nlook: {scene: track}\n")
    ask = lambda *sweep: _draws(SimpleNamespace(config=str(f), sweep=list(sweep), n=None, seed=1, default_n=1))
    clips = ask("motion.bounce=0.75,1.45", "look.hair=bob,bun")
    assert sorted((c[2]["motion"]["bounce"], c[2]["look"]["hair"]) for c in clips) == [(.75, "bob"), (.75, "bun"), (1.45, "bob"), (1.45, "bun")]
    assert all(c[2]["look"]["scene"] == "track" for c in clips)
    with pytest.raises(ValueError, match="motion.bounce"):
        ask("motion.bounc=1,2")


def test_captions_show_only_what_changes():
    config = params.set_value(params.set_value(params.load("cycling"), "camera.azimuth", {"each": [30, 60]}), "look.scene", {"each": ["lab"]})
    assert [caption for *_, caption in params.batch(config, 1, 3)] == ["azimuth 30", "azimuth 60"]
