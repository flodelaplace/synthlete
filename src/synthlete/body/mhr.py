"""The MHR body (Meta, Apache 2.0) with named parameters, in metres.

World axes everywhere in Synthlete: X to the athlete's left, Y up, Z forward.
"""
from __future__ import annotations

import numpy as np
import torch

N_MODEL = 204                      # pose + segment lengths; identity and face come after
N_IDENTITY = 45
# natural spread of segment lengths, in metres (one standard deviation) around the average body
_SPREAD = {"scale_uplegs": .016, "scale_lowlegs": .015, "scale_spine_length": .016, "scale_uparms": .010,
           "scale_lowarms": .009, "scale_shoulder_width": .007, "scale_hip_width": .005}


class MHRBody:
    def __init__(self, folder, lod: int = 1, device: str = "cpu"):
        from mhr import MHR
        self.device = torch.device(device)
        self.model = MHR.from_files(folder=folder, device=self.device, lod=lod).eval()
        rig = np.load(f"{folder}/rig.npz")
        self.joints = [str(x) for x in rig["joint_names"]]
        self.names = [str(x) for x in rig["parameter_names"]][:N_MODEL]
        low, high = np.full(N_MODEL, -np.inf), np.full(N_MODEL, np.inf)
        for i, a, b in zip(rig["limit_parameter_index"], rig["limit_min"], rig["limit_max"]):
            if i < N_MODEL:
                low[i], high[i] = max(low[i], a), min(high[i], b)
        self.low, self.high = self.tensor(low), self.tensor(high)
        self.n_all = rig["parameter_transform"].reshape(-1, len(rig["parameter_names"])).shape[1]
        self.faces = self.model.faces.cpu().numpy()

    def tensor(self, x) -> torch.Tensor:
        return torch.as_tensor(np.asarray(x), dtype=torch.float32, device=self.device)

    def index(self, *names: str) -> list[int]:
        return [self.names.index(n) for n in names]

    def joint(self, *names: str) -> list[int]:
        return [self.joints.index(n) for n in names]

    def fk(self, params: torch.Tensor) -> torch.Tensor:
        """Joint positions (batch, 127, 3)."""
        full = torch.nn.functional.pad(params, (0, self.n_all - params.shape[1]))
        c = self.model.character_torch
        return c.joint_parameters_to_skeleton_state(c.model_parameters_to_joint_parameters(full))[..., :3] * .01

    @torch.no_grad()
    def vertices(self, params: torch.Tensor, identity: torch.Tensor, batch: int = 32) -> torch.Tensor:
        return torch.cat([self.model(identity, p, None)[0] for p in params.split(batch)]) * .01

    @torch.no_grad()
    def bmi(self, params: torch.Tensor, identity: torch.Tensor) -> float:
        """Body mass index from the mesh volume, with a density of 1.0 kg per litre."""
        v = self.vertices(params, identity)[0]
        t = v[torch.as_tensor(self.faces.astype(np.int64), device=self.device)]
        volume = float((t[:, 0] * torch.linalg.cross(t[:, 1], t[:, 2])).sum() / 6)
        # same shape at another size: mass grows with height cubed, so scale to a height of 1.75 m
        height = float(v[:, 1].max() - v[:, 1].min())
        return 1000 * volume * (self.reference_height / height) ** 3 / self.reference_height ** 2

    reference_height = 1.75

    def random_shape(self, rng: np.random.Generator, spread: float = 1.0, bmi: float | None = None) -> tuple[torch.Tensor, torch.Tensor]:
        """Segment lengths (as model parameters) and identity coefficients of a new person."""
        p = np.zeros(N_MODEL)
        for name, sd in _SPREAD.items():
            p[self.names.index(name)] = 10 * spread * sd * np.clip(rng.standard_normal(), -2, 2)      # 1 unit = 10 cm
        identity = self.tensor(spread * .8 * np.clip(rng.standard_normal(N_IDENTITY), -2, 2))[None]
        params = self.tensor(p)
        if bmi is not None:                       # the first coefficient carries nearly all the build
            low, high = -2.6, 2.6
            for _ in range(12):
                identity[0, 0] = .5 * (low + high)
                low, high = (low, float(identity[0, 0])) if self.bmi(params[None], identity) > bmi else (float(identity[0, 0]), high)
        return params, identity


@torch.no_grad()
def solve(residual, x: torch.Tensor, low, high, steps: int = 20, damping: float = 1e-3, max_step: float = .3) -> torch.Tensor:
    """Gauss-Newton for many frames at once, inside joint limits. residual(x, rows) -> (len(rows), n)."""
    n, p = x.shape
    eps = 1e-3
    rows = torch.arange(n, device=x.device)
    eye = torch.eye(p, device=x.device)
    probe = torch.cat([torch.zeros(1, p, device=x.device), eps * eye])
    for _ in range(steps):
        r = residual((x[:, None] + probe).reshape(-1, p), rows.repeat_interleave(p + 1)).reshape(n, p + 1, -1)
        jac = ((r[:, 1:] - r[:, :1]) / eps).transpose(1, 2)
        g = (jac.transpose(1, 2) @ r[:, 0, :, None])[..., 0]
        h = jac.transpose(1, 2) @ jac + damping * eye
        # Joints that would pass a limit stop there, and the others are solved again to make up for it. Clipping
        # afterwards instead makes the solution jump around the limit and never settle.
        stopped, d = torch.zeros_like(x, dtype=torch.bool), torch.zeros_like(x)
        for _ in range(4):
            free = (~stopped).float()
            rhs = -(g + (h @ (d * stopped)[..., None])[..., 0]) * free
            a = h * free[:, :, None] * free[:, None] + torch.diag_embed(1 - free)
            step = torch.linalg.solve(a, rhs[..., None])[..., 0].clamp(-max_step, max_step)
            d = torch.where(stopped, d, step)
            over = ~stopped & ((x + d < low) | (x + d > high))
            if not over.any():
                break
            d = torch.where(over, torch.minimum(torch.maximum(x + d, low), high) - x, d)
            stopped |= over
        x = torch.minimum(torch.maximum(x + d.clamp(-max_step, max_step), low), high)
    return x
