"""The bike has the measures of a bike that exists, whatever the rider's size."""

import numpy as np
import pytest

from synthlete import bicycle

BB = .27


def rider(height, drop, far):
    """Hands on the hoods, for a saddle at a usual height."""
    saddle = BB + .39 * height
    y, z = saddle - drop, far
    knuckles = np.array([[.2, y + .008, z + .08], [-.2, y + .008, z + .08]])
    return saddle, knuckles - [0, .02, .08], knuckles


@pytest.mark.parametrize("height", [1.50, 1.60, 1.75, 1.90, 2.00])
def test_frame_of_the_right_size(height):
    saddle, hands, knuckles = rider(height, .04, .47 + .1 * (height - 1.5))
    m = bicycle.build(height, BB, saddle, -.21, hands, knuckles)["measures"]
    assert .96 <= m["wheelbase"] <= 1.05 and .0799 <= m["head_tube"] <= .2401 and 0 <= m["spacers"] <= .0401


def test_sizes_go_with_the_height():
    cranks = [bicycle.crank_length(h) for h in (1.50, 1.62, 1.75, 1.93)]
    assert cranks == sorted(cranks) and cranks[0] <= .1625 and cranks[-1] >= .175
    small, tall = (bicycle.build(h, BB, *[f(h) for f in (lambda h: BB + .39 * h,)], -.21, *rider(h, .04, .5)[1:])["measures"] for h in (1.55, 1.95))
    assert tall["wheelbase"] > small["wheelbase"] and tall["stack"] > small["stack"]


def test_odd_bikes_are_named():
    saddle, hands, knuckles = rider(1.75, .04, .50)
    good = bicycle.build(1.75, BB, saddle, -.21, hands, knuckles)["measures"]
    assert bicycle.odd(good) == []
    up = np.array([0, .30, 0])                    # the bar far above the saddle
    assert "bar height" in bicycle.odd(bicycle.build(1.75, BB, saddle, -.21, hands + up, knuckles + up)["measures"])
    away = np.array([0, 0, .20])
    assert "stem" in bicycle.odd(bicycle.build(1.75, BB, saddle, -.21, hands + away, knuckles + away)["measures"])
