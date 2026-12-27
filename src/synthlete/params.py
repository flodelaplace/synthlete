"""Parameters: fixed values, random ranges, choices, and one-factor sweeps.

In a config file every parameter is one of
    cadence: 90                                          fixed
    cadence: {uniform: [60, 105]}                        random in a range
    cadence: {normal: [88, 8], min: 60, max: 110}        random around a mean
    setting: {choice: [indoor, road]}                    random pick

The same config, seed and index always give the same values. Each parameter has its own random stream, so adding or
fixing one parameter does not change the others.
"""
from __future__ import annotations

import hashlib
from importlib import resources
from pathlib import Path

import numpy as np
import yaml

_KINDS = ("uniform", "normal", "choice")


def _is_draw(node) -> bool:
    return isinstance(node, dict) and any(k in node for k in _KINDS)


def _rng(seed: int, index: int, path: str) -> np.random.Generator:
    digest = hashlib.sha256(f"{seed}/{index}/{path}".encode()).digest()
    return np.random.default_rng(int.from_bytes(digest[:8], "little"))


def _draw(node: dict, rng: np.random.Generator, path: str):
    kinds = [k for k in _KINDS if k in node]
    if len(kinds) != 1:
        raise ValueError(f"{path}: use exactly one of {', '.join(_KINDS)}")
    kind, arg = kinds[0], node[kinds[0]]
    extra = set(node) - {kind} - ({"min", "max"} if kind == "normal" else set())
    if extra:
        raise ValueError(f"{path}: unknown key {sorted(extra)}")
    if kind == "choice":
        if not isinstance(arg, list) or not arg:
            raise ValueError(f"{path}: choice needs a non-empty list")
        return arg[int(rng.integers(len(arg)))]
    if not (isinstance(arg, list) and len(arg) == 2):
        raise ValueError(f"{path}: {kind} needs two numbers")
    a, b = float(arg[0]), float(arg[1])
    if kind == "uniform":
        if a > b:
            raise ValueError(f"{path}: uniform range is reversed")
        return round(float(rng.uniform(a, b)), 4)
    low, high = float(node.get("min", -np.inf)), float(node.get("max", np.inf))
    if b < 0 or low > high:
        raise ValueError(f"{path}: invalid normal parameters")
    return round(float(np.clip(rng.normal(a, b), low, high)), 4)


def sample(config: dict, seed: int = 0, index: int = 0) -> dict:
    """One set of concrete values drawn from a config."""
    def walk(node, path):
        if _is_draw(node):
            return _draw(node, _rng(seed, index, path), path)
        if isinstance(node, dict):
            return {k: walk(v, f"{path}.{k}" if path else str(k)) for k, v in node.items()}
        return node
    return walk(config, "")


def set_value(params: dict, path: str, value) -> dict:
    """Copy of params with one dotted path replaced. The path must exist, so a typo is an error."""
    keys = path.split(".")
    out = dict(params)
    node = out
    for key in keys[:-1]:
        if not isinstance(node.get(key), dict):
            raise KeyError(f"unknown parameter: {path}")
        node[key] = dict(node[key])
        node = node[key]
    if keys[-1] not in node:
        raise KeyError(f"unknown parameter: {path}")
    node[keys[-1]] = value
    return out


def sweep(config: dict, path: str, values: list, seed: int = 0, index: int = 0) -> list[dict]:
    """Same subject, same scene: only one parameter changes."""
    base = sample(config, seed, index)
    return [set_value(base, path, value) for value in values]


def load(name_or_path: str) -> dict:
    """A config file, or the name of a built-in sport."""
    path = Path(name_or_path)
    if path.suffix in (".yaml", ".yml"):
        text = path.read_text(encoding="utf-8")
    else:
        builtin = resources.files("synthlete") / "configs" / f"{name_or_path}.yaml"
        if not builtin.is_file():
            raise FileNotFoundError(f"no built-in sport named '{name_or_path}' (available: {', '.join(sports())})")
        text = builtin.read_text(encoding="utf-8")
    config = yaml.safe_load(text)
    if not isinstance(config, dict):
        raise ValueError(f"{name_or_path}: not a valid config")
    return config


def sports() -> list[str]:
    folder = resources.files("synthlete") / "configs"
    return sorted(f.name[:-5] for f in folder.iterdir() if f.name.endswith(".yaml"))
