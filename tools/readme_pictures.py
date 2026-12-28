"""Make every picture of the documentation again, with the commands a user would type.

    python tools/readme_pictures.py work_folder [part ...]

Parts: films, hero, trail, sheets, or the name of one sheet. Finished clips are not made twice.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from synthlete.cli import main
from synthlete.score import read_angles

DOCS = Path(__file__).parents[1] / "docs"


def sweep(**values) -> list[str]:
    return [part for k, v in values.items() for part in ("--sweep", f"{k.replace('__', '.')}={v}")]


FILMS = {                                          # the film on the first page: one athlete of each sport
    "cycling": ["cycling", "--seed", "4", *sweep(motion__duration=2.6, camera__azimuth=62, camera__distance=2.7, look__scene="workshop", look__fit="tight", look__outfit="bright", camera__type="tripod")],
    "running": ["running", "--seed", "6", *sweep(motion__duration=2.6, motion__elbow_flexion=78, motion__arm_swing=1.05, camera__azimuth=70, look__scene="track", camera__type="car", camera__distance=3.2)],
    "squat": ["squat_barbell", "--seed", "3", *sweep(motion__duration=2.6, camera__azimuth=50, look__scene="gym", camera__distance=3.2)],
}
CLEAR = {"look__fit": "tight", "look__outfit": "bright", "look__scene": "gym", "camera__distance": 2.9}
TRAIL = ["running", "--seed", "6", *sweep(motion__duration=3, motion__elbow_flexion=78, motion__arm_swing=1.05, look__scene="path", camera__type="car", camera__azimuth=35, camera__distance=3.6)]
SHEETS = {
    "athletes": ["cycling", "-n", "12", "--seed", "2"],
    "runners": ["running", "-n", "12", "--seed", "2"],
    "positions": {"cycling": 2, "cycling_aero": 3, "cycling_standing": 5},                   # one athlete (seed) of each
    "squats": {"squat": 2, "squat_overhead": 4, "squat_barbell": 6, "squat_single_leg": 8},
    "trunk": ["cycling", "-n", "1", "--seed", "4", "--skeleton", "--columns", "2", *sweep(bike__trunk_angle="30,42,52", **CLEAR)],
    "viewpoints": ["cycling", "-n", "1", "--seed", "4", *sweep(camera__azimuth="25,60,90,140")],
    "builds": ["cycling", "-n", "1", "--seed", "4", "--columns", "3", *sweep(body__bmi="19,24,32", **CLEAR)],
    "cameras": ["cycling", "-n", "1", "--seed", "9", "--columns", "3", *sweep(look__scene="road", camera__type="roadside,car,drone")],
    "clothes": ["cycling", "-n", "1", "--seed", "5", "--columns", "2", *sweep(look__fit="tight,loose", look__outfit="bright", look__scene="gym", camera__distance=2.9)],
    "multicamera": ["cycling", "-n", "1", "--seed", "5", "--cameras", "4", "--columns", "2", *sweep(look__scene="lab", look__outfit="bright")],
}


def font(size, bold=False):
    from matplotlib import font_manager
    return ImageFont.truetype(font_manager.findfont("DejaVu Sans" + (":bold" if bold else "")), size)


def hero(clips: dict, target: Path, width: int = 400, fps: int = 12, seconds: float = 2.4) -> None:
    """Video, skeleton and knee angle of one clip per sport, side by side."""
    height, plot, gap, pictures, data = width * 9 // 16, 116, 6, [], {}
    for title, folder in clips.items():
        time, angles = read_angles(folder / "angles.mot")
        data[title] = (time - time[0], angles, *(sorted((folder / k).rglob("*.jpg")) for k in ("frames", "xray")))
    size = (len(clips) * (width + gap) - gap, 2 * height + gap + plot)
    for step in range(int(seconds * fps)):
        now, page = step / fps, Image.new("RGB", size, "white")
        d = ImageDraw.Draw(page)
        for k, (title, (time, angles, frames, xray)) in enumerate(data.items()):
            x, i = k * (width + gap), min(int(np.argmin(abs(time - now))), len(frames) - 1, len(xray) - 1)
            for row, files in enumerate((frames, xray)):
                page.paste(Image.open(files[i]).convert("RGB").resize((width, height), Image.LANCZOS), (x, row * (height + gap)))
            d.rounded_rectangle((x + 8, 8, x + 22 + d.textlength(title, font=font(14, True)), 32), 5, fill="#1b2430")
            d.text((x + 15, 20), title, font=font(14, True), fill="white", anchor="lm")
            top, use = 2 * height + gap + 32, time <= seconds
            d.text((x + 8, top - 16), "Knee flexion", font=font(12, True), fill="#1b2430", anchor="lm")
            knees = {s: angles[f"knee_angle_{s}"] for s in "lr"}
            low, high = (f(f(v[use]) for v in knees.values()) for f in (min, max))
            for s, colour, name, at in (("l", "#c8702a", "left", 118), ("r", "#2f6ca8", "right", 205)):
                xy = lambda t, v: (x + 8 + (width - 16) * t / seconds, top + 74 - 70 * (v - low) / max(high - low, 1))
                d.line([xy(t, v) for t, v in zip(time[use], knees[s][use])], fill=colour, width=2)
                value = float(np.interp(now, time, knees[s]))
                px, py = xy(now, value)
                d.ellipse((px - 4, py - 4, px + 4, py + 4), fill=colour)
                d.text((x + at, top - 16), f"{name} {value:.0f}°", font=font(12), fill=colour, anchor="lm")
        pictures.append(page)
    raw = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-framerate", str(fps), "-i", "-"]
    gif(raw, target, "null", b"".join(p.tobytes() for p in pictures))


def gif(source: list[str], target: Path, change: str, data: bytes | None = None) -> None:
    """A film as a GIF. The colours are chosen for what moves: no stains on skin and clothes."""
    from synthlete.render.review import ffmpeg
    look = f"{change},split[a][b];[a]palettegen=stats_mode=diff:max_colors=255[p];[b][p]paletteuse=dither=none"
    subprocess.run([ffmpeg(), "-v", "error", "-y", *source, "-vf", look, str(target)], input=data, check=True)
    print(target, f"{target.stat().st_size / 1e6:.1f} MB")


def review_gif(folder: Path, target: Path, width: int = 800, fps: int = 14) -> None:
    """The review video of a clip, as a picture that moves."""
    gif(["-i", str(folder / "review.mp4")], target, f"fps={fps},scale={width}:-1:flags=lanczos")


def make_sheet(name: str, command, work: Path, width: int = 1800) -> None:
    from synthlete.generate import sheet
    target = work / name / "sheet.jpg"
    if isinstance(command, list):
        main(["photo", *command, "-o", str(work / name)])
    else:
        for kind, seed in command.items():
            main(["photo", kind, "-n", "1", "--seed", str(seed), *sweep(camera__distance=3.4), "-o", str(work / name / kind)])
        sheet([[next((work / name / kind).rglob("frames/**/*.jpg"))] for kind in command], target, len(command), [kind.replace("_", " ") for kind in command])
    image = Image.open(target).convert("RGB")
    if image.width > width:
        image = image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)
    image.save(DOCS / f"{name}.jpg", quality=88, optimize=True)


if __name__ == "__main__":
    work, parts = Path(sys.argv[1]), sys.argv[2:] or ["films", "hero", "trail", "sheets"]
    if "films" in parts:
        for name, command in FILMS.items():
            main(["generate", *command, "-o", str(work / name), "--keep-pictures"])
    if "hero" in parts:
        hero({name.capitalize(): next(iter(sorted((work / name).glob("*/angles.mot")))).parent for name in FILMS}, DOCS / "hero.gif")
    if "trail" in parts:
        main(["generate", *TRAIL, "-o", str(work / "trail")])
        review_gif(next(iter(sorted((work / "trail").glob("*/review.mp4")))).parent, DOCS / "running.gif")
    for name, command in SHEETS.items():
        if "sheets" in parts or name in parts:
            make_sheet(name, command, work)
