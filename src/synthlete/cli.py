from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from . import __version__, assets, doctor, generate, params, score


def _draws(a):
    """(name, seed, settings, caption) of every clip asked for."""
    config = params.load(a.config)
    if not a.sweep:
        for i in range(a.n):
            yield f"{config['sport']}_{a.seed}_{i:04d}", a.seed * 100003 + i, params.sample(config, a.seed, i), ""
        return
    path, _, values = a.sweep.partition("=")
    values = [yaml.safe_load(v) for v in values.split(",")]
    for value, settings in zip(values, params.sweep(config, path, values, a.seed)):
        name = path.split(".")[-1]
        yield f"{config['sport']}_{a.seed}_{name}_{value}", a.seed * 100003, settings, f"{name.replace('_', ' ')} {value}"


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
    p.add_argument("config", help=f"a .yaml file or a sport: {', '.join(params.sports())}")
    p.add_argument("-n", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--output", default="clips")
    p.add_argument("--quality", choices=list(generate.QUALITY), default="standard")
    p.add_argument("--no-review", action="store_true", help="skip the video with the skeleton and the curves (twice as fast)")
    p.add_argument("--keep-pictures", action="store_true")
    p.add_argument("--sweep", help="same athlete, one setting changes, for example bike.trunk_angle=30,40,50")
    p = sub.add_parser("photo", help="pictures instead of videos: N athletes on one sheet")
    p.add_argument("config")
    p.add_argument("-n", type=int, default=8)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("-o", "--output", default="photos")
    p.add_argument("--quality", choices=list(generate.QUALITY), default="preview")
    p.add_argument("--columns", type=int, default=4)
    p.add_argument("--skeleton", action="store_true", help="add the picture with the OpenSim skeleton")
    p.add_argument("--sweep", help="same athlete, one setting changes, for example bike.trunk_angle=30,40,50")
    p = sub.add_parser("ui", help="open the page to choose settings and make clips")
    p.add_argument("--port", type=int, default=8600)
    p.add_argument("-o", "--output", default="clips")
    p = sub.add_parser("score", help="compare estimated angles with the truth")
    p.add_argument("truth")
    p.add_argument("estimate")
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
            generate.sheet(pictures, Path(a.output) / "sheet.jpg", a.columns, captions if a.sweep else None)
            print(Path(a.output) / "sheet.jpg")
        elif a.command == "ui":
            from .ui import server
            server.run(a.port, a.output)
        elif a.command == "generate":
            for name, seed, settings, _ in _draws(a):
                folder = Path(a.output) / name
                if (folder / "video.mp4").exists():
                    print(f"{folder}: already made")
                    continue
                info = generate.make(settings, folder, seed, a.quality, not a.no_review, a.keep_pictures,
                                     progress=lambda step, share: print(f"\r{folder}: {share:4.0%} {step:<24}", end="", flush=True))
                print("" if info["checks"]["valid"] else "  (feet or hands off the bike: see checks in clip.json)")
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
