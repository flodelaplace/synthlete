"""From settings to a finished clip: video, OpenSim angles, camera, and a review video with the bones and the curves."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import deque
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml

from .assets import MODEL, mhr_folder, missing

QUALITY = {"preview": (640, 360, 12), "standard": (1280, 720, 32), "high": (1920, 1080, 64)}
CAMERA = {"azimuth": 60., "side": "left", "height": 1.1, "distance": 3.1, "field_of_view": 62., "fps": 30, "type": "tripod"}
OUTDOOR_CAMERAS = ("car", "roadside", "drone")


def asset_folder() -> Path:
    return Path(os.environ.get("SYNTHLETE_ASSETS", Path.home() / ".cache" / "synthlete"))


def camera_path(settings: dict, frames: int, width: int, height: int, seed: int, speed: float = 0.) -> dict:
    """Pinhole camera, OpenCV convention: x to the right of the picture, y down, z ahead.  p = K (R (X - position)).

    Positions are given in axes that travel with the athlete. Types: tripod, handheld, and on the road car (a vehicle
    rides alongside), roadside (the camera stays put and turns while the athlete passes), drone (flies slowly around).
    """
    c = {**CAMERA, **settings}
    kind = c["type"]
    if kind not in ("tripod", "handheld", *OUTDOOR_CAMERAS):
        raise ValueError(f"unknown camera type: {kind}")
    if kind in OUTDOOR_CAMERAS and not speed:
        kind = "handheld"                                      # nothing rides past in a room
    hand = {"tripod": 0., "handheld": 1., "car": .8, "roadside": .5, "drone": .4}[kind]
    f = width / 2 / np.tan(np.radians(c["field_of_view"] / 2))
    t, rng = np.arange(frames) / c["fps"], np.random.default_rng([seed, 5])

    def shake(size, pace):
        """Hand movement: a sum of slow and quick waves."""
        waves = [rng.uniform(.5, 1) * np.sin(2 * np.pi * pace * k * t + rng.uniform(0, 2 * np.pi)) / k ** 1.1 for k in (1, 1.7, 2.9, 4.7, 7.9)]
        return size * np.sum(waves, 0) * hand
    az = np.radians(c["azimuth"]) + shake(np.radians(2.), .11)
    d = c["distance"] + shake(.08, .13)
    side = 1. if c["side"] == "left" else -1.
    lift, along = np.full(frames, float(c["height"])), np.zeros(frames)
    slow = lambda size, period: size * np.sin(2 * np.pi * t / period + rng.uniform(0, 2 * np.pi))
    if kind == "car":                                          # drifts forwards and backwards, and shivers with the road
        az, d = az + slow(np.radians(9), 11.), d + .4 + slow(.35, 7.)
        lift = lift + sum(rng.uniform(.5, 1) * .0025 * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) for f in (6.3, 8.9, 12.1))
    elif kind == "drone":
        az, d, lift = az + np.radians(rng.choice([-1, 1]) * 5.) * (t - t[-1] / 2), d + 1.4, lift + 1.9 + slow(.15, 6.)
    elif kind == "roadside":
        d, along = np.maximum(d, 3.6), -speed * (t - t[-1] / 2)
    target = np.stack([shake(.03, .45), .93 + shake(.025, .6), .08 + shake(.03, .4)], 1)
    position = np.stack([side * d * np.sin(az) + shake(.015, .6), lift + shake(.02, .8), d * np.cos(az) + .08 + along + shake(.015, .5)], 1)
    ahead = target - position
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    right = np.cross(ahead, [0., 1., 0.])
    right /= np.linalg.norm(right, axis=1, keepdims=True)
    down = np.cross(ahead, right)
    roll = shake(np.radians(.5), .5)[:, None]
    right, down = right * np.cos(roll) + down * np.sin(roll), down * np.cos(roll) - right * np.sin(roll)
    return {"camera_matrix": [[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]], "camera_path": {"position": position.tolist(), "rotation": np.stack([right, down, ahead], 1).tolist()}}


def project(points: np.ndarray, camera: dict) -> np.ndarray:
    """(frames, n, 3) in metres to (frames, n, 2) in pixels."""
    r, p, k = (np.array(x) for x in (camera["camera_path"]["rotation"], camera["camera_path"]["position"], camera["camera_matrix"]))
    q = np.einsum("fij,fnj->fni", r, points - p[:, None])
    return np.stack([k[0, 0] * q[..., 0] / q[..., 2] + k[0, 2], k[1, 1] * q[..., 1] / q[..., 2] + k[1, 2]], -1)


def _rotation(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Rotation from one triad of points (columns) to the same triad moved."""
    u, _, vt = np.linalg.svd((a - a.mean(1, keepdims=True)) @ (b - b.mean(1, keepdims=True)).T)
    return vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T


def _ground_truth(clip: dict, folder: Path, assets: Path) -> dict:
    from .truth.inverse_kinematics import Skeleton, bone_meshes, write_mot, write_trc
    truth = clip["truth"]
    skeleton = Skeleton(assets / "opensim" / MODEL, truth["standing"], truth["axes"])
    result = skeleton.angles(truth["landmarks"], clip["fps"])
    write_mot(folder / "angles.mot", result)
    write_trc(folder / "markers.trc", {k: v for k, v in truth["landmarks"].items() if not k.startswith("HEAD")}, clip["fps"])
    skeleton.model.printToXML(str(folder / "model.osim"))
    back = np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float)            # OpenSim axes to Synthlete axes
    t = result["transforms"].astype(float)
    moved = np.concatenate([np.einsum("ij,fbjk->fbik", back, t[..., :3]) , (t[..., 3] @ back.T)[..., None]], -1)
    # the renderer turns rotations with its own axes: hand it bones already expressed in Synthlete axes
    moved[..., :3] = np.einsum("fbij,kj->fbik", moved[..., :3], back)
    meshes = bone_meshes(skeleton, assets / "opensim" / "Geometry")
    # picture only: the model has no neck joint, so the skull is drawn on the head of the avatar
    names = list(result["bodies"])
    trunk = skeleton.angles({k: v[None] for k, v in truth["standing"].items()}, 1.)["transforms"][0, names.index("torso")].astype(float)
    trunk_r, trunk_p = back @ trunk[:, :3] @ back.T, back @ trunk[:, 3]
    axes = np.stack([truth["landmarks"][f"HEAD{i}"] for i in range(3)], -1)
    rest = np.stack([truth["standing"][f"HEAD{i}"] for i in range(3)], -1)
    turn = np.stack([_rotation(rest, a) for a in axes])
    skull = np.concatenate([turn @ trunk_r, ((trunk_p - rest.mean(1)) @ turn.transpose(0, 2, 1) + axes.mean(2))[..., None]], -1)
    moved = np.concatenate([moved, skull[:, None]], 1)
    for m in meshes:
        if m["name"].startswith(("hat_skull", "hat_jaw")):
            m["body"] = len(names)
    arrays = {"transforms": moved.astype(np.float32), "body": np.array([m["body"] for m in meshes])}
    for i, m in enumerate(meshes):
        arrays[f"points_{i}"] = (m["points"] @ back.T).astype(np.float32)
        arrays[f"ends_{i}"] = np.cumsum([len(p) for p in m["polygons"]])
        arrays[f"flat_{i}"] = np.concatenate(m["polygons"])
    np.savez(folder / "bones.npz", **arrays)
    return result


@lru_cache(maxsize=1)
def _body(folder: Path, device: str):
    from .body.mhr import MHRBody
    return MHRBody(folder, device=device)


def prepare(settings: dict, folder, seed: int = 0, quality: str = "standard", assets=None, device: str = "cpu") -> dict:
    """Everything except the pictures."""
    from .motion import cycling
    folder, assets = Path(folder), Path(assets or asset_folder())
    folder.mkdir(parents=True, exist_ok=True)
    if settings.get("sport", "cycling") != "cycling":
        raise ValueError(f"no movement yet for {settings['sport']}")
    body = _body(mhr_folder(assets), device)
    clip = cycling.ride(body, settings, seed)
    result = _ground_truth(clip, folder, assets)
    width, height, samples = QUALITY[quality]
    turns = clip["settings"]["motion"]["cadence"] / 60.
    speed = turns * 2.11 * 2.9 if settings.get("look", {}).get("scene") == "road" else 0.         # wheel of 2.11 m, gear of 2.9
    camera = camera_path(settings.get("camera", {}), len(clip["vertices"]), width, height, seed, speed)
    from .truth.landmarks import CENTRES
    centres = np.stack([clip["truth"]["landmarks"][n] for n in CENTRES], 1)
    np.savez_compressed(folder / "points.npz", names=list(CENTRES), points_3d=centres, points_2d=project(centres, camera), crank_angle=clip["crank_angle"])
    ball = {c: clip["joint_names"].index(f"{c}_ball") for c in "lr"}
    heel = {c: clip["joint_names"].index(f"{c}_subtalar") for c in "lr"}
    foot = lambda j, c: j[..., ball[c], :] - j[..., heel[c], :]
    pitch = np.stack([-np.arctan2(foot(clip["joints"], c)[:, 1], foot(clip["joints"], c)[:, 2]) + np.arctan2(foot(clip["rest_joints"], c)[1], foot(clip["rest_joints"], c)[2]) for c in "lr"], 1)
    np.savez(folder / "clip.npz", **{k: np.asarray(clip[k], np.float32) for k in ("vertices", "rest", "rest_joints", "crank_angle", "hands", "knuckles", "saddle")},
             faces=clip["faces"], joint_names=clip["joint_names"], pedal_pitch=pitch.astype(np.float32))
    info = {"sport": "cycling", "seed": seed, "fps": clip["fps"], "settings": clip["settings"], "look": settings.get("look", {}) | {"bike_colour": settings.get("bike", {}).get("colour", "black")},
            "checks": clip["checks"], "bottom_bracket": cycling.BB_HEIGHT, "speed": speed, "assets": str(assets), "render": {"width": width, "height": height, "samples": samples},
            "landmark_error_mm": {"mean": round(float(result["landmark_error_mm"].mean()), 1), "largest": round(float(result["landmark_error_mm"].max()), 1)}, **camera}
    (folder / "clip.json").write_text(json.dumps(info))
    (folder / "settings.yaml").write_text(yaml.safe_dump(settings, sort_keys=False))
    (folder / "camera.json").write_text(json.dumps({"width": width, "height": height, "fps": clip["fps"], "camera_matrix": camera["camera_matrix"], **camera["camera_path"]}))
    return info


def render(folder, xray: bool = False, frames: list[int] | None = None, progress=None) -> None:
    """Blender runs in its own process: it keeps a lot of memory and a crash there does not lose the clip."""
    python = os.environ.get("SYNTHLETE_BLENDER_PYTHON", sys.executable)
    folder = Path(folder).resolve()                           # Blender on Windows does not read relative paths from here
    command = [python, str(Path(__file__).parent / "render" / "blender.py"), str(folder)]
    command += ["--xray"] * xray + (["--frames", ",".join(map(str, frames))] if frames else [])
    work = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "PYTHONPATH": ""} if python != sys.executable else None)
    last: deque[str] = deque(maxlen=15)
    done = 0
    for line in work.stdout:
        last.append(line)
        if line.startswith("frame "):
            done += 1
            if progress:
                progress(done)
    if work.wait():
        raise RuntimeError("Blender stopped:\n" + "".join(last))
    if not any((folder / ("xray" if xray else "frames")).glob("*.jpg")):
        raise RuntimeError(f"Blender wrote no picture in {folder}:\n" + "".join(last))


def photo(settings: dict, folder, seed: int = 0, quality: str = "preview", skeleton: bool = False, assets=None) -> list[Path]:
    """One picture (and the same with the skeleton), to look at settings without waiting for a video."""
    settings = {**settings, "motion": {**settings.get("motion", {}), "duration": .4}, "camera": {**settings.get("camera", {}), "fps": 30}}
    folder = Path(folder)
    prepare(settings, folder, seed, quality, assets)
    out = []
    for name, xray in (("frames", False), ("xray", True))[:2 if skeleton else 1]:
        render(folder, xray, [6])
        out.append(folder / name / "00006.jpg")
    return out


def sheet(pictures: list[list[Path]], target, columns: int = 4, captions: list[str] | None = None) -> None:
    """Pictures side by side."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont
    flat = [p for group in pictures for p in group]
    images = [Image.open(p).convert("RGB") for p in flat]
    w, h, gap = *images[0].size, 6
    rows = -(-len(images) // columns)
    out = Image.new("RGB", (columns * (w + gap) - gap, rows * (h + gap) - gap), "white")
    font = ImageFont.truetype(font_manager.findfont("DejaVu Sans:bold"), h // 16)
    for i, image in enumerate(images):
        x, y = i % columns * (w + gap), i // columns * (h + gap)
        out.paste(image, (x, y))
        if captions:
            d = ImageDraw.Draw(out)
            text = captions[i // len(pictures[0])]
            d.rounded_rectangle((x + 10, y + 10, x + 26 + d.textlength(text, font=font), y + 22 + h // 16), 6, fill="#1b2430")
            d.text((x + 18, y + 16 + h // 32), text, font=font, fill="white", anchor="lm")
    out.save(target, quality=90)


def make(settings: dict, folder, seed: int = 0, quality: str = "standard", review: bool = True, keep_pictures: bool = False, assets=None, progress=None) -> dict:
    """One finished clip. `progress(step, share)` is called along the way."""
    from .render import review as pages
    say = progress or (lambda step, share: None)
    folder, assets = Path(folder), Path(assets or asset_folder())
    lacking = missing(assets)
    if lacking:
        raise FileNotFoundError(f"missing: {', '.join(lacking)}. Run: synthlete setup")
    say("movement and OpenSim", 0.)
    info = prepare(settings, folder, seed, quality, assets)
    count, views = int(round(info["settings"]["motion"]["duration"] * info["fps"])), 2 if review else 1
    for v, (name, xray) in enumerate((("frames", False), ("xray", True))[:views]):
        render(folder, xray, progress=lambda n, v=v: say("skeleton" if v else "pictures", .1 + .85 * (v + n / count) / views))
        if name == "frames":
            pages.write_video(folder, name, folder / "video.mp4", info["fps"])
    if review:
        say("review video", .96)
        pages.make(folder, folder / "review.mp4")
    if not keep_pictures:
        for name in ("frames", "xray"):
            for picture in (folder / name).glob("*.jpg"):
                picture.unlink()
            if (folder / name).exists():
                (folder / name).rmdir()
        for work in ("clip.npz", "bones.npz"):
            (folder / work).unlink()
    say("done", 1.)
    return info
