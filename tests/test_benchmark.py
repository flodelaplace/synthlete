"""What the benchmark says about a clip is what was filmed."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from benchmark import filmed  # noqa: E402


def draw(kind, scene, treadmill, glasses="outdoors"):
    return {"sport": "running", "camera": {"type": kind}, "look": {"scene": scene, "treadmill": treadmill, "glasses": glasses}}


def test_settings_are_those_filmed():
    room = filmed(draw("drone", "gym", False), {"treadmill": True, "look": {"glasses": False}})
    assert room["camera"]["type"] == "handheld" and room["look"] == {"scene": "gym", "treadmill": True, "glasses": False}
    road = filmed(draw("drone", "road", True), {"treadmill": False, "look": {"glasses": True}})
    assert road["camera"]["type"] == "drone" and road["look"] == {"scene": "road", "treadmill": False, "glasses": True}
