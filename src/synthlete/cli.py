from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

from . import __version__, assets, doctor, generate, params, score


def _draws(a):
    """(name, seed, settings, caption) of every clip asked for."""
    from .ui.describe import check
    config = params.load(a.config)
    for text in a.sweep or []:
        path, values = params.parse_values(text)
        group, _, key = path.partition(".")
        if key and "." not in key:                             # a setting that exists but is not written in this file
            check({group: {key: {"each": values}}})
            config = {**config, group: {key: None, **(config.get(group) or {})}}
        config = params.set_value(config, path, {"each": values})
    if getattr(a, "cameras", None):
        config["cameras"] = {"count": a.cameras, "desync": getattr(a, "desync", 0.)}
    check(config)
    n = a.n or (1 if a.sweep or params.grid(config) else a.default_n)
    return [(name, a.seed * 100003 + i, settings, caption) for name, i, settings, caption in params.batch(config, n, a.seed)]


def _clips(a) -> int:
    """All the clips, one after the other. Finished clips are skipped, a clip that fails does not stop the others."""
    todo, failed, began, made = _draws(a), [], time.time(), 0
    left = [t for t in todo if not generate.finished(Path(a.output) / t[0])]
    print(f"{len(todo)} clips" + (f", {len(todo) - len(left)} already made" if len(left) < len(todo) else ""), flush=True)
    for k, (name, seed, settings, _) in enumerate(left):
        folder = Path(a.output) / name
        rest = f", about {(time.time() - began) / made * (len(left) - k) / 60:.0f} min left" if made else ""
        try:
            info = generate.make(settings, folder, seed, a.quality, not a.no_review, a.keep_pictures,
                                 progress=lambda step, share: print(f"\r[{k + 1}/{len(left)}{rest}] {name}: {share:4.0%} {step:<24}", end="", flush=True))
            made += 1
            print("" if info["checks"]["valid"] else "  (this body cannot quite do this movement: see checks in clip.json)")
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
            failed.append(name)
            print(f"\n{name} failed: {error}", file=sys.stderr)
        generate.write_index(a.output)
    if failed:
        print(f"{len(failed)} failed: {', '.join(failed)}. Run the same command again to retry them.", file=sys.stderr)
    return int(bool(failed))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="synthlete", description="Synthetic sports videos with OpenSim ground truth")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="check this machine")
    p = sub.add_parser("sample", help="draw parameters for N clips")
    p.add_argument("config", help=f"a .yaml file or a sport: {', '.join(params.sports())}")
    p.add_argument("-n", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
    p = sub.add_parser("setup", help="download the body model and the OpenSim model (once)")
    p = sub.add_parser("generate", help="make N clips: video, OpenSim angles, camera")
    p.set_defaults(default_n=1)
    p.add_argument("config", help=f"a .yaml file or a sport: {', '.join(params.sports())}")
    p.add_argument("-n", type=int, help="number of athletes (1)")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--output", default="clips")
    p.add_argument("--cameras", type=int, help="number of fixed cameras all around, with their calibration files")
    p.add_argument("--desync", type=float, default=0., help="cameras start at random within this many seconds (0)")
    p.add_argument("--quality", choices=list(generate.QUALITY), default="standard")
    p.add_argument("--no-review", action="store_true", help="skip the video with the skeleton and the curves (twice as fast)")
    p.add_argument("--keep-pictures", action="store_true")
    p.add_argument("--sweep", action="append", metavar="SETTING=VALUES", help="one clip per value for the same athlete: bike.trunk_angle=30,40,50 or camera.azimuth=30:90:15. Repeat it to cross several settings")
    p = sub.add_parser("photo", help="pictures instead of videos: N athletes on one sheet")
    p.set_defaults(default_n=8)
    p.add_argument("config")
    p.add_argument("-n", type=int, help="number of athletes (8)")
    p.add_argument("--cameras", type=int, help="number of fixed cameras all around")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--output", default="photos")
    p.add_argument("--quality", choices=list(generate.QUALITY), default="preview")
    p.add_argument("--columns", type=int, default=4)
    p.add_argument("--skeleton", action="store_true", help="add the picture with the OpenSim skeleton")
    p.add_argument("--sweep", action="append", metavar="SETTING=VALUES", help="one clip per value for the same athlete: bike.trunk_angle=30,40,50 or camera.azimuth=30:90:15. Repeat it to cross several settings")
    p = sub.add_parser("ui", help="open the page to choose settings and make clips")
    p.add_argument("config", nargs="?", default="cycling", help="settings to start from")
    p.add_argument("--port", type=int, default=8600)
    p.add_argument("-o", "--output", default="clips")
    p = sub.add_parser("score", help="compare estimated angles with the truth: two files, or two folders")
    p.add_argument("truth", help="angles.mot, or a folder of clips")
    p.add_argument("estimate", help="a .mot or .csv file, or a folder of files named like the clips")
    p.add_argument("--json", action="store_true")
    a = parser.parse_args(argv)
    try:
        if a.command == "doctor":
            print("\n".join(doctor.report()[0]))
        elif a.command == "sample":
            config = params.load(a.config)
            print(yaml.safe_dump_all([params.sample(config, a.seed, i) for i in range(a.n)], sort_keys=False), end="")
        elif a.command == "setup":
            assets.setup(generate.asset_folder())
        elif a.command == "photo":
            pictures, captions = [], []
            for name, seed, settings, caption in _draws(a):
                print(name, flush=True)
                pictures.append(generate.photo(settings, Path(a.output) / name, seed, a.quality, a.skeleton))
                captions.append(caption)
            generate.sheet(pictures, Path(a.output) / "sheet.jpg", a.columns, captions if any(captions) else None)
            print(Path(a.output) / "sheet.jpg")
        elif a.command == "ui":
            from .ui import server
            server.run(a.port, a.output, config=a.config)
        elif a.command == "generate":
            return _clips(a)
        elif Path(a.truth).is_dir():
            result = score.compare_folder(a.truth, a.estimate)
            if a.json:
                print(json.dumps(result, indent=1))
                return 0
            print(f"{result['clips']} clips compared" + (f", {len(result['missing'])} WITHOUT an estimate: {', '.join(result['missing'])}" if result["missing"] else ""))
            if result["partial"]:
                print(f"{len(result['partial'])} compared on less than 90% of their time: {', '.join(result['partial'])}")
            print(f"{'mean of all curves (degrees)':<30}{'RMSE':>8}{'worst':>8}{'offset':>8}{'curves':>8}")
            for name, r in result["angles"].items():
                print(f"{name:<30}{r['rmse']:>8.1f}{r['worst']:>8.1f}{r['offset']:>+8.1f}{r['curves']:>8}")
        else:
            result = score.compare(a.truth, a.estimate)
            if a.json:
                print(json.dumps(result, indent=1))
            else:
                print(f"{'angle (degrees)':<28}{'RMSE':>8}{'offset':>8}{'range err.':>12}")
                for name, r in result.items():
                    print(f"{name:<28}{r['rmse']:>8.1f}{r['offset']:>+8.1f}{r['range_error']:>+12.1f}")
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
