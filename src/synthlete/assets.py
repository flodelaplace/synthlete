"""Download what Synthlete needs from the official sources. Nothing is redistributed here."""
from __future__ import annotations

import http.client
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODEL = "RajagopalLaiUhlrich2023.osim"
_COMMIT = "d9b05d470b1a481c222372c85b75772faf8f7792"
_MODELS = f"https://raw.githubusercontent.com/opensim-org/opensim-models/{_COMMIT}"


def mhr_folder(folder: Path) -> Path:
    inner = Path(folder) / "mhr" / "assets"
    return inner if inner.exists() else Path(folder) / "mhr"


def missing(folder: Path) -> list[str]:
    folder = Path(folder)
    out = [] if (mhr_folder(folder) / "rig.npz").exists() else ["body model"]
    model = folder / "opensim" / MODEL
    if not model.exists() or any(not (folder / "opensim" / "Geometry" / n).exists() for n in _bones(model)):
        out.append("OpenSim model")
    return out


def _bones(model: Path) -> list[str]:
    return sorted(set(re.findall(r"[A-Za-z0-9_]+\.vtp", model.read_text(encoding="utf-8"))))


def _fetch(url: str, target: Path) -> None:
    if target.exists():
        return
    for wait in (2, 5, 15, 30, None):         # a busy server or a short cut in the network
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "synthlete"}), timeout=60) as answer:
                data = answer.read()
            break
        except (OSError, http.client.HTTPException) as problem:
            code = getattr(problem, "code", 500)
            if wait is None or (code < 500 and code not in (408, 429)):          # a missing page will not come back
                raise
            time.sleep(wait)
    part = target.with_suffix(target.suffix + ".part")
    part.write_bytes(data)
    part.replace(target)                      # a file that exists is a complete file


def setup(folder: Path, say=print) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    wanted = missing(folder)
    if not wanted:
        say(f"Everything is already in {folder}")
        return
    if "OpenSim model" in wanted:
        say("OpenSim model and bones (Rajagopal, Lai, Uhlrich 2023)...")
        bones = folder / "opensim" / "Geometry"
        bones.mkdir(parents=True, exist_ok=True)
        _fetch(f"{_MODELS}/Models/Rajagopal/{MODEL}", folder / "opensim" / MODEL)
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: _fetch(f"{_MODELS}/Geometry/{n}", bones / n), _bones(folder / "opensim" / MODEL)))
    if "body model" in wanted:
        say("MHR body model (Meta, Apache 2.0)...")
        for wait in (10, 40, None):
            if subprocess.run([sys.executable, "-m", "mhr.download_assets", "--lod", "1", "--dest", str(folder / "mhr")]).returncode == 0:
                break
            if wait is None:
                raise RuntimeError("the body model could not be downloaded. Run synthlete setup again in a few minutes: it goes on where it stopped")
            say(f"The download failed. New try in {wait} seconds...")
            time.sleep(wait)
    say(f"Ready. Files are in {folder}")
