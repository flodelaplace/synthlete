"""From settings to a finished clip: video, OpenSim angles, camera, and a review video with the bones and the curves."""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from collections import deque
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml

from . import cameras as rig
from .assets import MODEL, mhr_folder, missing

QUALITY = {"preview": (640, 360, 12), "standard": (1280, 720, 32), "high": (1920, 1080, 64)}
CAMERA = {"azimuth": 60., "side": "left", "height": 1.1, "distance": 3.1, "field_of_view": 62., "fps": 30, "type": "tripod"}
OUTDOOR_CAMERAS = ("car", "roadside", "drone")
OUTDOORS = ("road", "track", "path")
DECK = .17                                         # height of the belt of the treadmill, m


def asset_folder() -> Path:
    return Path(os.environ.get("SYNTHLETE_ASSETS", Path.home() / ".cache" / "synthlete"))


def camera_path(settings: dict, frames: int, width: int, height: int, seed: int, speed: float = 0., place: np.ndarray | None = None, deck: float = 0., aim: float = .93) -> dict:
    """Pinhole camera, OpenCV convention: x to the right of the picture, y down, z ahead.  p = K (R (X - position)).

    Positions are given in axes that travel with the athlete. Types: tripod, handheld, and on the road car (a vehicle
    rides alongside), roadside (the camera stays put and turns while the athlete passes), drone (flies slowly around).
    `place` is where the athlete is along the way when the axes stay on the ground: a hand-held camera then turns to follow.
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
    target = np.stack([shake(.03, .45), aim + shake(.025, .6), .08 + shake(.03, .4)], 1)
    target[:, 1] += deck
    if place is not None and kind != "tripod":
        target[:, 2] += place[:frames]
    position = np.stack([side * d * np.sin(az) + shake(.015, .6), lift + shake(.02, .8), d * np.cos(az) + .08 + along + shake(.015, .5)], 1)
    position[:, 1] += deck
    ahead = target - position
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    right = np.cross(ahead, [0., 1., 0.])
    right /= np.linalg.norm(right, axis=1, keepdims=True)
    down = np.cross(ahead, right)
    roll = shake(np.radians(.5), .5)[:, None]
    right, down = right * np.cos(roll) + down * np.sin(roll), down * np.cos(roll) - right * np.sin(roll)
    return {"camera_matrix": [[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]], "camera_path": {"position": position.tolist(), "rotation": np.stack([right, down, ahead], 1).tolist()}}


def frame(camera: dict, top: float, width: int, height: int) -> tuple[dict, float]:
    """The camera and the height to aim at. When the hands go high, it aims higher and steps back until everything fits."""
    if top <= 2.:
        return camera, .93
    half = height / width * np.tan(np.radians(camera["field_of_view"] / 2))
    return {**camera, "distance": round(float(max(camera["distance"], (top / 2 + .12) / half + .35)), 2)}, top / 2


def step_back(camera: dict, speed: float, seconds: float) -> dict:
    """At the roadside, a long pass is filmed from further away with a longer lens: the athlete stays large enough far from the camera."""
    away = float(np.clip(.5 * speed * seconds / 2, camera["distance"], max(camera["distance"], 7.)))
    lens = np.degrees(2 * np.arctan(np.tan(np.radians(camera["field_of_view"] / 2)) * camera["distance"] / away))
    return {**camera, "distance": round(away, 2), "field_of_view": round(float(lens), 2)} if away > camera["distance"] else camera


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
    # picture only: the model has no shoulder blade and no neck joint. Arms and skull are drawn where the avatar has them
    names = list(result["bodies"])
    for side, shift in result["shoulder_shift"].items():
        for bone in ("humerus", "ulna", "radius", "hand"):
            moved[:, names.index(f"{bone}_{side.lower()}"), :, 3] += shift @ back.T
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
    from .motion import movement
    from .ui.describe import check
    check(settings)
    folder, assets = Path(folder), Path(assets or asset_folder())
    folder.mkdir(parents=True, exist_ok=True)
    sport = settings.get("sport", "cycling")
    module, move = movement(sport)
    look = {**settings.get("look", {})}
    outside = look.get("scene", "studio") in OUTDOORS
    treadmill = sport == "running" and not outside and (look.get("scene", "studio") != "lab" or bool(look.get("treadmill", False)))
    body = _body(mhr_folder(assets), device)
    several = rig.expand(settings, CAMERA, seed)
    moving = module.settings(settings)["motion"]
    asked, late = float(moving["duration"]), max(c["delay"] for c in several) if several else 0.
    # the runner crosses the picture in front of cameras that stand still, otherwise the axes travel with the athlete
    crossing = sport == "running" and not treadmill and (not outside or bool(several) or settings.get("camera", {}).get("type", "tripod") == "tripod")
    if crossing:
        asked = min(asked, float(moving["run_length"]) / float(moving["speed"]))
        settings = {**settings, "motion": {**settings.get("motion", {}), "duration": asked}}
    if several:                                                # the truth goes on until the last camera stops
        settings = {**settings, "motion": {**settings.get("motion", {}), "duration": asked + late}}
    clip = move(body, settings, seed)
    fit, clothes = look.get("fit", "tight"), {}
    if fit not in ("tight", "loose"):
        raise ValueError(f"look.fit is tight or loose, not {fit}")
    if fit == "loose":                                         # worked out in the axes of the athlete
        from .motion import cloth
        for name, c in cloth.dress(clip, sleeve=2. if look.get("outfit") == "long_sleeves" else .60, seed=seed).items():
            clothes |= {f"{name}_faces": c["faces"], f"{name}_points": c["points"].astype(np.float32)}
    place = (np.arange(len(clip["vertices"])) / clip["fps"] - asked / 2) * clip["speed"] if crossing else None
    if crossing or treadmill:                                  # from the axes of the athlete to those of the ground
        shift = np.zeros((len(clip["vertices"]), 1, 3))
        shift[..., 1], shift[..., 2] = DECK if treadmill else 0., 0. if place is None else place[:, None]
        clip["vertices"], clip["joints"] = clip["vertices"] + shift, clip["joints"] + shift
        clip["truth"]["landmarks"] = {k: v + shift.reshape(len(shift), *[1] * (v.ndim - 2), 3) for k, v in clip["truth"]["landmarks"].items()}
        clothes = {k: v + shift.astype(np.float32) if k.endswith("points") else v for k, v in clothes.items()}
    result = _ground_truth(clip, folder, assets)
    width, height, samples = QUALITY[quality]
    if sport == "cycling":
        speed = clip["settings"]["motion"]["cadence"] / 60. * 2.11 * 2.9 if outside else 0.        # wheel of 2.11 m, gear of 2.9
    else:
        speed = 0. if crossing else clip["speed"]              # how fast the ground (or the belt) goes by in these axes
    if crossing and several:                                   # nobody runs into a camera
        for c in several:
            a, end = np.radians(c["azimuth"]), float(np.abs(place).max()) + 1.2
            if abs(c["distance"] * np.sin(a)) < .9 and abs(c["distance"] * np.cos(a)) < end:
                c["distance"] = end / abs(np.cos(a))
    from .truth.landmarks import CENTRES
    centres, fps = np.stack([clip["truth"]["landmarks"][n] for n in CENTRES], 1), clip["fps"]
    count = int(round(asked * fps))
    top = float(clip["vertices"][..., 1].max()) if sport == "squat" else 0.
    outline = clip["vertices"][:, ::40]                        # enough points to know if the whole body is in the picture
    whole = lambda p, c: ((p := project(p, c)) > 0).all((1, 2)) & (p < [width, height]).all((1, 2))
    if several:
        views, seen, inside = [], [], []
        for c in several:
            c, aim = frame(c, top, width, height)
            still = camera_path(c, 1, width, height, seed, deck=DECK if treadmill else 0., aim=aim)
            view = {"name": c["name"], "delay": c["delay"], "camera_matrix": still["camera_matrix"], **{k: still["camera_path"][k][0] for k in ("position", "rotation")}}
            at = rig.between(centres, np.arange(count) + c["delay"] * fps)
            fixed = {"camera_matrix": still["camera_matrix"], "camera_path": {k: np.repeat([view[k]], count, 0) for k in ("position", "rotation")}}
            seen.append(project(at, fixed))
            inside.append(whole(rig.between(outline, np.arange(count) + c["delay"] * fps), fixed))
            views.append(view)
        camera = {"cameras": views, "reference": next(v["name"] for v in views if v["delay"] == 0)}
        rig.write(folder / "calibration", views, width, height, fps)
        points = {"cameras": [v["name"] for v in views], "points_2d": np.stack(seen), "in_picture": np.stack(inside)}
    else:
        placed, aim = frame({**CAMERA, **settings.get("camera", {})}, top, width, height)
        if outside and speed and placed["type"] == "roadside":
            placed = step_back(placed, speed, (len(clip["vertices"]) - 1) / clip["fps"])
        if placed["distance"] != {**CAMERA, **settings.get("camera", {})}["distance"]:
            settings = {**settings, "camera": {**settings.get("camera", {}), **{k: placed[k] for k in ("distance", "field_of_view")}}}
        camera = camera_path(placed, len(clip["vertices"]), width, height, seed, speed if outside else 0., place, DECK if treadmill else 0., aim)
        points = {"points_2d": project(centres, camera), "in_picture": whole(outline, camera)}
    np.savez_compressed(folder / "points.npz", names=list(CENTRES), points_3d=centres, **({"crank_angle": clip["crank_angle"]} if sport == "cycling" else {"on_the_ground": clip["stance"].astype(bool)}), **points)
    glasses = look.get("glasses", False)
    if glasses not in (True, False, "outdoors"):
        raise ValueError(f"look.glasses is true, false or outdoors, not {glasses}")
    look["glasses"] = glasses is True or (glasses == "outdoors" and outside)
    extra, more = {}, {}
    if sport != "cycling":
        extra = {"toes": clip["toes"].astype(np.float32)}
        more = {"treadmill": treadmill, "deck": DECK, "crossing": crossing, "run_end": float(np.abs(place).max()) if crossing else 0.}
        look["helmet"] = False
        with (folder / "events.csv").open("w", newline="", encoding="utf-8") as f:
            table = csv.writer(f)
            table.writerows([("time_s", "side", "event"), *((f"{when:.4f}", {"l": "left", "r": "right"}.get(c, c), what) for when, c, what in clip["events"])])
    ball = {c: clip["joint_names"].index(f"{c}_ball") for c in "lr"}
    heel = {c: clip["joint_names"].index(f"{c}_subtalar") for c in "lr"}
    foot = lambda j, c: j[..., ball[c], :] - j[..., heel[c], :]
    pitch = np.stack([-np.arctan2(foot(clip["joints"], c)[:, 1], foot(clip["joints"], c)[:, 2]) + np.arctan2(foot(clip["rest_joints"], c)[1], foot(clip["rest_joints"], c)[2]) for c in "lr"], 1)
    np.savez(folder / "clip.npz", **clothes, **extra, **{k: np.asarray(clip[k], np.float32) for k in ("vertices", "rest", "rest_joints", "crank_angle", "hands", "knuckles", "saddle", "saddle_top", "elbows", "bike_lean", "held") if k in clip},
             faces=clip["faces"], joint_names=clip["joint_names"], pedal_pitch=pitch.astype(np.float32))
    info = {"sport": sport, "seed": seed, "fps": clip["fps"], "settings": clip["settings"], "look": look | {"bike_colour": settings.get("bike", {}).get("colour", "black")},
            "checks": clip["checks"], "bottom_bracket": getattr(module, "BB_HEIGHT", None), "speed": speed, **more, "pictures": count, "assets": str(assets), "render": {"width": width, "height": height, "samples": samples},
            "landmark_error_mm": {"mean": round(float(result["landmark_error_mm"].mean()), 1), "largest": round(float(result["landmark_error_mm"].max()), 1)},
            "shoulder_shift_mm": round(1000 * max((float(np.linalg.norm(v, axis=1).max()) for v in result["shoulder_shift"].values()), default=0.)), **camera}
    (folder / "clip.json").write_text(json.dumps(info))
    if several:
        settings["motion"]["duration"] = asked
    else:
        (folder / "camera.json").write_text(json.dumps({"width": width, "height": height, "fps": clip["fps"], "ground_speed": speed if outside else 0., "camera_matrix": camera["camera_matrix"], **camera["camera_path"]}))
    (folder / "settings.yaml").write_text(yaml.safe_dump(settings, sort_keys=False))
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
    if not any((folder / ("xray" if xray else "frames")).rglob("*.jpg")):
        raise RuntimeError(f"Blender wrote no picture in {folder}:\n" + "".join(last))


def photo(settings: dict, folder, seed: int = 0, quality: str = "preview", skeleton: bool = False, assets=None) -> list[Path]:
    """One picture (and the same with the skeleton), to look at settings without waiting for a video. A squat is shown at its lowest point."""
    from .motion.defaults import SQUAT
    squat, motion, duration, fps = settings.get("sport") == "squat", settings.get("motion", {}), .4, 30
    if squat:
        time = {**SQUAT["motion"], **motion}
        duration, fps = .25 * time["rest"] + .45 + 1.1 * time["down_time"], 15
    settings = {**settings, "motion": {**motion, "duration": duration, "run_length": 99.}, "camera": {**settings.get("camera", {}), "fps": fps}}
    folder = Path(folder)
    prepare(settings, folder, seed, quality, assets)
    out, shown = [], 6
    if squat:
        with np.load(folder / "clip.npz") as clip:
            shown = int(clip["vertices"][..., 1].max(1).argmin())
    for name, xray in (("frames", False), ("xray", True))[:2 if skeleton else 1]:
        render(folder, xray, [shown])
        out += sorted((folder / name).rglob(f"{shown:05d}.jpg"))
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


def write_index(folder) -> None:
    """index.csv: one line per finished clip with all its settings, to sort and compare."""
    rows = []
    for path in sorted(Path(folder).glob("*/clip.json")):
        if finished(path.parent):
            info, row = json.loads(path.read_text()), {"clip": path.parent.name}

            def flat(node, name):
                for k, v in node.items():
                    if isinstance(v, dict):
                        flat(v, f"{name}{k}.")
                    elif not isinstance(v, list):
                        row[name + k] = v
            flat(yaml.safe_load((path.parent / "settings.yaml").read_text()), "")
            rows.append({**row, "movement_ok": info["checks"]["valid"], "skeleton_error_mm": info["landmark_error_mm"]["mean"]})
    with (Path(folder) / "index.csv").open("w", newline="", encoding="utf-8") as f:
        table = csv.DictWriter(f, list(dict.fromkeys(k for r in rows for k in r)))
        table.writeheader()
        table.writerows(rows)


def finished(folder) -> bool:
    folder = Path(folder)
    if not (folder / "clip.json").exists():
        return False
    several = json.loads((folder / "clip.json").read_text()).get("cameras")
    return all((folder / "videos" / f"{c['name']}.mp4").exists() for c in several) if several else (folder / "video.mp4").exists()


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
    several = [c["name"] for c in info.get("cameras", [])]
    total, before = info["pictures"] * (max(1, len(several)) + bool(review)), 0
    for name, xray in (("frames", False), ("xray", True))[:2 if review else 1]:
        render(folder, xray, progress=lambda n: say("skeleton" if xray else "pictures", .1 + .85 * (before + n) / total))
        before = info["pictures"] * max(1, len(several))
        if xray:
            continue
        if several:
            (folder / "videos").mkdir(exist_ok=True)
            for camera in several:
                pages.write_video(folder, f"frames/{camera}", folder / "videos" / f"{camera}.mp4", info["fps"])
        else:
            pages.write_video(folder, name, folder / "video.mp4", info["fps"])
    if review:
        say("review video", .96)
        pages.make(folder, folder / "review.mp4")
        if several:
            pages.views(folder, folder / "views.mp4")
    if not keep_pictures:
        for name in ("frames", "xray"):
            for picture in (folder / name).rglob("*.jpg"):
                picture.unlink()
            for part in [*(folder / name / c for c in several), folder / name]:
                if part.exists():
                    part.rmdir()
        for work in ("clip.npz", "bones.npz"):
            (folder / work).unlink()
    say("done", 1.)
    return info
