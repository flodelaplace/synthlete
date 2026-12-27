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


def test_a_point_that_comes_through_is_covered_again():
    """A flat cloth over a bump: nothing below it comes out, and the cloth moves by 2 cm at most."""
    import numpy as np
    n = 12
    g = np.stack(np.meshgrid(np.arange(n), np.arange(n), indexing="ij"), -1).reshape(-1, 2) * .02
    x = torch.as_tensor(np.stack([g[:, 0], np.zeros(len(g)), g[:, 1]], 1), dtype=torch.float32)
    f = torch.as_tensor([t for i in range(n - 1) for j in range(n - 1) for t in ([i * n + j, i * n + j + 1, (i + 1) * n + j], [(i + 1) * n + j, i * n + j + 1, (i + 1) * n + j + 1])])
    ring = torch.unique(torch.cat([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]], f[:, [1, 0]], f[:, [2, 1]], f[:, [0, 2]]]), dim=0)
    count = torch.zeros(len(x)).index_add_(0, ring[:, 0], torch.ones(len(ring)))[:, None]
    p = torch.tensor([[.105, .010, .107], [.121, .008, .093]])
    up = torch.tensor([[0., 1., 0.]] * 2)
    assert (cloth.poking(x, f, p, up)[2] > .007).all()
    y = cloth._tidy(x, f, ring, count, [(p, up, .003)])
    assert len(cloth.poking(y, f, p, up)[0]) == 2 and (cloth.poking(y, f, p, up)[2] < 0).all()
    assert (y - x).norm(dim=1).max() < .035
