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

    def bones(self, params: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Rotation (batch, 127, 3, 3) and position (batch, 127, 3) of every bone."""
        full = torch.nn.functional.pad(params, (0, self.n_all - params.shape[1]))
        c = self.model.character_torch
        state = c.joint_parameters_to_skeleton_state(c.model_parameters_to_joint_parameters(full))
        x, y, z, w = torch.nn.functional.normalize(state[..., 3:7], dim=-1).unbind(-1)
        r = torch.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z),
                         2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)
        return r.reshape(*x.shape, 3, 3), state[..., :3] * .01

    @torch.no_grad()
    def hinge_axes(self, rest: torch.Tensor) -> dict[str, torch.Tensor]:
        """Axis (3,) of the knees and ankles of the standing body, found by bending each of them a little."""
        out, r0 = {}, self.bones(rest[None])[0][0]
        for side in "rl":
            for name, bend, above, below in (("knee", "knee_bend", "upleg", "lowleg"), ("ankle", "foot_bend", "lowleg", "talocrural")):
                p = rest.clone()
                p[self.index(f"{side}_{bend}")] += .3
                r = self.bones(p[None])[0][0]
                i, j = self.joints.index(f"{side}_{above}"), self.joints.index(f"{side}_{below}")
                turn = r[j] @ r0[j].T @ (r[i] @ r0[i].T).T
                axis = torch.stack([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]])
                out[f"{name}_{side}"] = axis / axis.norm()
        return out

    @torch.no_grad()
    def bone_landmarks(self, params: torch.Tensor, rest: torch.Tensor, identity: torch.Tensor) -> dict[str, torch.Tensor]:
        """Anatomical landmarks carried by the bones, as they sit on the standing body."""
        from ..truth.landmarks import BONES, CENTRES, MHR_LOD1
        skin = self.vertices(rest[None], identity)[0]
        r0, p0 = self.bones(rest[None])
        r, p = self.bones(params)
        out = {}
        for name, vertex in MHR_LOD1.items():
            j = self.joints.index(BONES[name])
            out[name] = p[:, j] + torch.einsum("bij,j->bi", r[:, j], r0[0, j].T @ (skin[vertex] - p0[0, j]))
        for name, joint in CENTRES.items():
            out[name] = p[:, self.joints.index(joint)]
        # three points of the skull. OpenSim models carry the head on the trunk; these let a picture of the skull nod
        j = self.joints.index("c_head")
        for i, offset in enumerate(torch.eye(3) * .1):
            out[f"HEAD{i}"] = p[:, j] + torch.einsum("bij,j->bi", r[:, j], r0[0, j].T @ offset.to(p))
        return out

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

    def random_shape(self, rng: np.random.Generator, spread: float = 1.0, bmi: float | None = None, figure: float | None = None) -> tuple[torch.Tensor, torch.Tensor]:
        """Segment lengths (as model parameters) and identity coefficients of a new person.

        figure: -1 = typical man (wide shoulders, narrow hips), +1 = typical woman, in between = in between.
        """
        p = np.zeros(N_MODEL)
        for name, sd in _SPREAD.items():
            p[self.names.index(name)] = 10 * spread * sd * np.clip(rng.standard_normal(), -2, 2)      # 1 unit = 10 cm
        identity = self.tensor(spread * .8 * np.clip(rng.standard_normal(N_IDENTITY), -2, 2))[None]
        if figure is not None:                    # the second coefficient carries the shape of shoulders, chest and hips
            identity[0, 1] = 1.7 * figure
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
