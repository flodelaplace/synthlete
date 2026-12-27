from __future__ import annotations

import argparse
import json
import sys

import yaml

from . import __version__, doctor, params, score


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="synthlete", description="Synthetic sports videos with OpenSim ground truth")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="check this machine")
    p = sub.add_parser("sample", help="draw parameters for N clips")
    p.add_argument("config", help=f"a .yaml file or a sport: {', '.join(params.sports())}")
    p.add_argument("-n", type=int, default=1)
    p.add_argument("--seed", type=int, default=0)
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
        else:
            result = score.compare(a.truth, a.estimate)
            if a.json:
                print(json.dumps(result, indent=1))
            else:
                print(f"{'angle (degrees)':<28}{'RMSE':>8}{'offset':>8}{'range err.':>12}")
                for name, r in result.items():
                    print(f"{name:<28}{r['rmse']:>8.1f}{r['offset']:>+8.1f}{r['range_error']:>+12.1f}")
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
