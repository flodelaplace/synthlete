"""Tell the user what works on this machine and what to install."""
from __future__ import annotations

import platform
import shutil
import sys
from importlib import metadata, util

_NEEDS = {"bpy": "rendering", "opensim": "ground truth angles", "mhr": "body model"}


def _version(module: str) -> str:
    try:
        return metadata.version(module)
    except metadata.PackageNotFoundError:   # conda or hand-made installs carry no pip record
        return "(version unknown)"


def report(folder: str = ".") -> tuple[list[str], bool]:
    lines = [f"Python {platform.python_version()} on {platform.system()} {platform.machine()}", "Scoring: ready"]
    ready = True
    if sys.version_info[:2] != (3, 13):
        ready = False
        lines.append("Generating: needs Python 3.13 (Blender's Python package requires it)")
    for module, use in _NEEDS.items():
        if util.find_spec(module) is None:
            ready = False
            lines.append(f"  missing  {module} ({use})")
        else:
            lines.append(f"  found    {module} {_version(module)} ({use})")
    free = shutil.disk_usage(folder).free / 1e9
    lines.append(f"Free disk space here: {free:.0f} GB" + ("" if free > 10 else " (10 GB recommended)"))
    if not ready:
        lines.append('Next: pip install -e ".[generate]" in the synthlete folder, with Python 3.13')
        return lines, ready
    from . import assets, generate
    left = assets.missing(generate.asset_folder())
    lines.append(f"Models in {generate.asset_folder()}: " + (f"missing {', '.join(left)}" if left else "found"))
    lines.append("Next: synthlete setup" if left else "Ready to make videos. Try: synthlete generate examples/short.yaml --quality preview")
    return lines, not left
