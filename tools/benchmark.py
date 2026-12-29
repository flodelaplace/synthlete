"""Choose, make and pack a fixed set of clips.

    python tools/benchmark.py plan   list.yaml            choose the seeds that spread skins, clothes, places and cameras best
    python tools/benchmark.py check  list.yaml folder     work out every movement without pictures, keep the draws that hold
    python tools/benchmark.py make   list.yaml folder     make the videos. The same command goes on where it stopped
    python tools/benchmark.py pack   list.yaml folder     copy what is published to folder/pack, and the archives to deposit to folder/deposit
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import yaml

from synthlete import generate, params

FPS = {"cycling": 30, "squat": 30}                             # running keeps 30 or 60
SPREAD = ("look.skin", "look.outfit", "look.fit", "look.scene", "look.hair", "camera.side", "camera.type", "motion.foot_strike")
EVEN = ("body.height", "body.figure", "body.bmi", "camera.azimuth", "bike.trunk_angle", "motion.cadence", "motion.speed", "motion.depth")
SOURCE = "https://github.com/flodelaplace/synthlete/blob/main"
PUBLIC = ("video.mp4", "angles.mot", "markers.trc", "points.npz", "camera.json", "events.csv", "settings.yaml")


def get(settings: dict, path: str):
    for key in path.split("."):
        settings = settings.get(key) if isinstance(settings, dict) else None
    return settings


def config_of(part: dict, laboratory: list | None = None) -> dict:
    config = params.load(part["config"])
    if config["sport"] in FPS:
        config = params.set_value(config, "camera.fps", FPS[config["sport"]])
    for path, value in part.get("fixed", {}).items():
        config = params.set_value(config, path, value)
    for path, values in part.get("change", {}).items():
        config = params.set_value(config, path, {"each": values})
    if part.get("laboratory"):
        config = {**params.set_value(config, "look.scene", "lab"), "cameras": laboratory}
    return config


def clips(plan: dict):
    """(name, seed of the clip, settings) of every clip of the list."""
    for title, part in plan["parts"].items():
        for number, i in enumerate(part["athletes"]):
            for name, k, settings, what in params.batch(config_of(part, plan.get("laboratory")), i + 1, part["seed"]):
                if k == i:
                    yield f"{title}_{number + 1:02d}" + (f"_{what.split()[-1]}" if what else ""), part["seed"] * 100003 + i, settings


def unevenness(config: dict, seed: int, count: int) -> float:
    """0 = every skin, place, camera... comes as often as the others, and sizes and viewpoints cover their range."""
    drawn, total = [params.sample(config, seed, i) for i in range(count)], 0.
    for path in SPREAD:
        node = get(config, path)
        if isinstance(node, dict) and "choice" in node:
            seen, wanted = Counter(str(get(d, path)) for d in drawn), Counter(map(str, node["choice"]))
            total += sum(abs(seen[v] / count - n / len(node["choice"])) for v, n in wanted.items())
    for path in EVEN:
        node = get(config, path)
        if isinstance(node, dict) and "uniform" in node:
            low, high = node["uniform"]
            at = np.sort([(get(d, path) - low) / (high - low) for d in drawn])
            total += 2 * float(np.abs(at - (np.arange(count) + .5) / count).mean())
    return total


def plan(path: Path, tries: int = 400) -> None:
    data, so_far = yaml.safe_load(path.read_text()), {"look.skin": Counter(), "look.outfit": Counter()}
    for order, (title, part) in enumerate(data["parts"].items()):
        config, count = config_of(part), part["count"]
        weight = int(np.prod([len(v) for v in part.get("change", {}).values()] or [1]))

        def seen(seed, what):
            return so_far[what] + Counter({v: n * weight for v, n in Counter(str(get(params.sample(config, seed, i), what)) for i in range(count)).items()})

        def cost(seed):                                        # this part, then the whole set
            total = unevenness(config, seed, count)
            for what in so_far:
                options, now = get(config, what)["choice"], seen(seed, what)
                total += 3 * sum(abs(now[str(v)] / now.total() - 1 / len(options)) for v in options)
            return total
        if "seed" not in part:                                 # every part has its own seeds: never the same athlete twice
            first = 1000 * (order + 1)
            part["seed"], part["athletes"] = min(range(first, first + tries), key=cost), list(range(count))
            print(title, "ok", flush=True)
        so_far = {what: seen(part["seed"], what) for what in so_far}
    save(path, data)


def save(path: Path, data: dict) -> None:
    head = "".join(line for line in path.read_text().splitlines(True) if line.startswith("#"))
    body = yaml.safe_dump({k: v for k, v in data.items() if k != "parts"}, sort_keys=False) + "parts:\n"
    for title, part in data["parts"].items():
        body += f"  {title}: {yaml.safe_dump(part, default_flow_style=True, sort_keys=False, width=1000).strip()}\n"
    path.write_text(head + body)


def problem(info: dict, folder: Path) -> str:
    """Why a draw is refused, or nothing."""
    whole = float(np.load(folder / "points.npz")["in_picture"].mean())
    if not info["checks"]["valid"]:
        return "the body cannot do this movement"
    if info["landmark_error_mm"]["mean"] > 15 or info["landmark_error_mm"]["largest"] > 60:
        return f"the skeleton leaves the body: {info['landmark_error_mm']}"
    if whole < (.55 if info.get("crossing") else .97):         # a runner who crosses the picture comes in and goes out
        return f"whole body in the picture only {whole:.0%} of the time"
    return ""


def check(path: Path, folder: Path, only: list[str]) -> None:
    """The movement and OpenSim, without pictures nor cloth (cloth changes no angle)."""
    data = yaml.safe_load(path.read_text())
    for title, part in data["parts"].items():
        if only and title not in only or part.get("checked"):
            continue
        kept, i, config = [], 0, config_of(part, data.get("laboratory"))
        while len(kept) < part["count"]:
            why = ""
            for name, k, settings, _ in params.batch(config, i + 1, part["seed"]):
                if k != i or why or name.endswith("_loose"):
                    continue
                began, work = time.time(), folder / "check" / title / name
                info = generate.prepare(params.set_value(settings, "look.fit", "tight"), work, part["seed"] * 100003 + i)
                why = problem(info, work)
                (work / "clip.npz").unlink()                   # large, and only useful to make pictures
                print(f"{title} {name} {time.time() - began:.0f} s {why or 'ok'}", flush=True)
            kept += [] if why else [i]
            i += 1
        data = yaml.safe_load(path.read_text())                # another process may have written its parts meanwhile
        data["parts"][title] |= {"athletes": kept, "checked": True}
        save(path, data)


def make(path: Path, folder: Path, free: float, disk: str) -> int:
    data, failed = yaml.safe_load(path.read_text()), []
    todo = list(clips(data))
    for n, (name, seed, settings) in enumerate(todo):
        if generate.finished(folder / "clips" / name):
            continue
        left = shutil.disk_usage(disk).free / 2 ** 30
        if left < free:
            print(f"stopped: {left:.1f} GB left on {disk}", flush=True)
            return 2
        began = time.time()
        try:
            info = generate.make(settings, folder / "clips" / name, seed, data.get("quality", "standard"), review=False)
            print(f"{time.strftime('%H:%M')} {n + 1}/{len(todo)} {name} {time.time() - began:.0f} s {problem(info, folder / 'clips' / name)}", flush=True)
        except Exception as error:                             # one clip must not stop the night
            failed.append(name)
            print(f"{name} failed: {error}", flush=True)
    return int(bool(failed))


def filmed(settings: dict, info: dict) -> dict:
    """The settings as they were filmed: a draw may ask for a drone in a room or a treadmill on a road, which is not done."""
    camera, look = {**settings.get("camera", {})}, {**settings["look"]}
    if camera.get("type") in generate.OUTDOOR_CAMERAS and look.get("scene", "studio") not in generate.OUTDOORS:
        camera["type"] = "handheld"
    if "treadmill" in look:
        look["treadmill"] = bool(info.get("treadmill", False))
    if "glasses" in look:
        look["glasses"] = info["look"]["glasses"]
    return {**settings, "camera": camera, "look": look}


def pack(path: Path, folder: Path) -> None:
    data, out, index = yaml.safe_load(path.read_text()), folder / "pack", []
    names = [name for name, _, _ in clips(data)]
    lacking = [n for n in names if not generate.finished(folder / "clips" / n)]
    if lacking:
        sys.exit(f"{len(lacking)} clips are not made yet: {', '.join(lacking[:5])}...")
    for name in names:
        source, target = folder / "clips" / name, out / name
        target.mkdir(parents=True, exist_ok=True)
        for file in [source / f for f in PUBLIC] + [f for part in ("videos", "calibration") for f in sorted((source / part).rglob("*"))]:
            if file.is_file():
                copy = target / file.relative_to(source)
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, copy)
        info = json.loads((source / "clip.json").read_text())
        row = {"clip": target.name, "sport": info["sport"], "fps": info["fps"], "pictures": info["pictures"], "videos": len(info.get("cameras", [0]))}
        s = filmed(yaml.safe_load((source / "settings.yaml").read_text()), info)
        (target / "settings.yaml").write_text(yaml.safe_dump(s, sort_keys=False))
        row |= {k.split(".")[-1]: get(s, k) for k in ("body.height", "body.bmi", "body.figure", "camera.azimuth", "camera.side", "camera.type", "look.skin", "look.outfit", "look.fit", "look.scene")}
        if info.get("cameras"):                                # one viewpoint makes no sense for eight cameras
            row |= {"azimuth": "", "side": "", "type": "fixed"}
        index.append(row)
    keys = list(dict.fromkeys(k for r in index for k in r))
    (out / "index.csv").write_text("\n".join([",".join(keys), *(",".join(str(round(r[k], 3) if isinstance(r.get(k), float) else r.get(k, "")) for k in keys) for r in index)]) + "\n")
    card = (path.parent / "README.md").read_text(encoding="utf-8").replace("**In preparation: not published yet.**\n", "")
    card = re.sub(r"\]\((?!http|laboratory)(?:\.\./)?([^)]+)\)", lambda m: f"]({SOURCE}/{'' if '/' in m[1] else 'benchmark/'}{m[1]})", card)
    (out / "README.md").write_text(card, encoding="utf-8")
    for name in ("laboratory.jpg", path.name):
        shutil.copyfile(path.parent / name, out / name)
    files = sorted(f for f in out.rglob("*") if f.is_file() and f.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(out).as_posix()}\n" for f in files))
    print(f"{len(index)} clips, {sum(r['videos'] for r in index)} videos, {sum(f.stat().st_size for f in out.rglob('*') if f.is_file()) / 1e6:.0f} MB in {out}")
    deposit(out, folder / "deposit")


def deposit(pack: Path, target: Path) -> None:
    """One archive per sport and one for the laboratory. Unzipped in the same folder, they give the pack back."""
    target.mkdir(exist_ok=True)
    groups: dict[str, list[Path]] = {}
    for clip in sorted(p for p in pack.iterdir() if p.is_dir()):
        groups.setdefault("laboratory" if clip.name.startswith("lab_") else clip.name.split("_")[0], []).append(clip)
    for name, folders in groups.items():
        with zipfile.ZipFile(target / f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(f for d in folders for f in d.rglob("*") if f.is_file()):
                z.write(f, f.relative_to(pack).as_posix())
    for f in (p for p in pack.iterdir() if p.is_file()):
        shutil.copyfile(f, target / f.name)
    print(f"{', '.join(f'{k}.zip ({len(v)} clips)' for k, v in groups.items())} in {target}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["plan", "check", "make", "pack"])
    p.add_argument("list", type=Path)
    p.add_argument("folder", type=Path, nargs="?")
    p.add_argument("--only", nargs="*", default=[], help="check: only these parts")
    p.add_argument("--keep-free", type=float, default=3., help="stop when the disk has less than this, in GB")
    p.add_argument("--disk", default="/", help="the disk to watch")
    a = p.parse_args()
    if a.step == "plan":
        plan(a.list)
    elif a.step == "check":
        check(a.list, a.folder, a.only)
    elif a.step == "make":
        sys.exit(make(a.list, a.folder, a.keep_free, a.disk))
    else:
        pack(a.list, a.folder)
