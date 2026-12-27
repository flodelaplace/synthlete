"""Clothes on a simple body made of tubes: no body model needed."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")
from synthlete.motion import cloth  # noqa: E402


def test_clean_edges():
    n = 30
    x, y = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, n))
    p = np.stack([x.ravel(), y.ravel(), 0 * x.ravel()], 1)
    a = np.arange(n * n).reshape(n, n)
    q = np.stack([a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]], -1).reshape(-1, 4)
    faces = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    g = cloth.Garment(faces, .63 - np.linalg.norm(p, axis=1))                       # a disc
    x = g.on(p)
    assert np.abs(np.linalg.norm(x[g.border], axis=1) - .63).max() < .01            # the border is round, not in steps
    t = x[g.faces]
    area = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])[:, 2] / 2
    assert (area > 0).all() and area.sum() == pytest.approx(np.pi * .63 ** 2, rel=.02)
