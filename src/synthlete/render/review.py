"""Review video: the clip, the OpenSim skeleton inside the body, and the angle curves with a moving cursor."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np

CURVES = {"cycling": [("Hip flexion", "hip_flexion"), ("Knee flexion", "knee_angle"), ("Ankle", "ankle_angle"), ("Hip adduction", "hip_adduction")]}
CURVES["running"] = CURVES["squat"] = CURVES["cycling"]
INK, PAPER, GRID, LEFT, RIGHT = "#1b2430", "#ffffff", "#e3e7ec", "#e07a1f", "#1f6fd6"


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        found = shutil.which("ffmpeg")
        if not found:
            raise RuntimeError("ffmpeg not found: pip install imageio-ffmpeg") from None
        return found


def _encoder(program: str) -> list[str]:
    known = subprocess.run([program, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return ["-c:v", "libx264", "-crf", "17", "-preset", "medium"] if "libx264" in known else ["-c:v", "libopenh264", "-b:v", "12M"]


def write_video(folder, name: str, target, fps: float) -> None:
    """Video from numbered pictures."""
    program = ffmpeg()
    subprocess.run([program, "-y", "-v", "error", "-framerate", str(fps), "-i", str(Path(folder) / name / "%05d.jpg"), *_encoder(program), "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(target)], check=True)


def curves(result, sport: str, width: int, height: int):
    """Picture of the curves and, for each panel, how to place the cursor."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    time, angles = result
    panels = CURVES[sport]
    fig, axes = plt.subplots(1, len(panels), figsize=(width / 100, height / 100), dpi=100, facecolor=PAPER)
    fig.subplots_adjust(left=.035, right=.985, top=.80, bottom=.15, wspace=.16)
    boxes = []
    for ax, (title, name) in zip(axes, panels):
        for side, colour in (("l", LEFT), ("r", RIGHT)):
            ax.plot(time, angles[f"{name}_{side}"], color=colour, lw=2, solid_capstyle="round")
        ax.set_title(title, loc="left", fontsize=13, color=INK, fontweight="bold", pad=30)
        ax.set_xlim(time[0], time[-1])
        ax.margins(y=.12)
        ax.grid(axis="y", color=GRID, lw=1)
        ax.tick_params(colors="#66717f", labelsize=10, length=0)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}°")
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:g} s")
        for s in ax.spines.values():
            s.set_visible(False)
    fig.canvas.draw()
    picture = np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    for ax, (_, name) in zip(axes, panels):
        b = ax.get_window_extent()
        boxes.append((name, b.x0, height - b.y1, b.x1, height - b.y0, *ax.get_ylim()))
    plt.close(fig)
    return picture, boxes


def make(folder, target, stills: list[int] | None = None) -> None:
    """Two views side by side (clip, skeleton) above the curves. With `stills`, writes pictures instead of a video."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont
    from ..score import read_angles
    folder = Path(folder)
    info = json.loads((folder / "clip.json").read_text())
    time, angles = read_angles(folder / "angles.mot")
    w, h = 960, 540
    base, boxes = curves((time, angles), info["sport"], 2 * w, 400)
    font = lambda size, weight="normal": ImageFont.truetype(font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight=weight)), size)
    small, label = font(17, "bold"), font(20, "bold")
    count = min(len(time), info.get("pictures", len(time)))

    def page(i):
        out = Image.new("RGB", (2 * w, h + 400), PAPER)
        for k, name in enumerate(("frames", "xray")):
            out.paste(Image.open(folder / name / info.get("reference", "") / f"{i:05d}.jpg").resize((w, h), Image.LANCZOS), (k * w, 0))
        out.paste(Image.fromarray(base), (0, h))
        d = ImageDraw.Draw(out)
        for x, text in ((16, "Synthetic video" + (f", {info['reference']}" if "reference" in info else "")), (w + 16, "OpenSim skeleton")):
            size = d.textlength(text, font=label)
            d.rounded_rectangle((x, 14, x + size + 24, 50), 8, fill=INK)
            d.text((x + 12, 32), text, font=label, fill="white", anchor="lm")
        for name, x0, y0, x1, y1, low, high in boxes:
            x = x0 + (x1 - x0) * (time[i] - time[0]) / (time[-1] - time[0])
            d.line((x, h + y0, x, h + y1), fill="#9aa5b1", width=2)
            place = x0
            for side, word, colour in (("l", "Left", LEFT), ("r", "Right", RIGHT)):
                v = angles[f"{name}_{side}"][i]
                y = h + y1 - (y1 - y0) * (v - low) / (high - low)
                d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=colour, outline="white", width=2)
                d.ellipse((place, h + y0 - 23, place + 12, h + y0 - 11), fill=colour)
                d.text((place + 18, h + y0 - 17), f"{word} {v:.0f}°", font=small, fill=INK, anchor="lm")
                place += 125
        return out
    if stills:
        for i in stills:
            page(i).save(Path(target).with_name(f"{Path(target).stem}_{i:05d}.png"))
        return
    program = ffmpeg()
    pipe = subprocess.Popen([program, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{2 * w}x{h + 400}", "-r", str(info["fps"]), "-i", "-",
                             *_encoder(program), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)], stdin=subprocess.PIPE)
    for i in range(count):
        pipe.stdin.write(page(i).tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise RuntimeError("the review video could not be written")


def views(folder, target) -> None:
    """All the cameras on one picture, on the common clock: a camera that has not started or has stopped is dark."""
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont
    folder = Path(folder)
    info = json.loads((folder / "clip.json").read_text())
    cameras, fps, n = info["cameras"], info["fps"], info["pictures"]
    columns = int(np.ceil(np.sqrt(len(cameras))))
    rows = -(-len(cameras) // columns)
    w = 2 * (1920 // columns // 2)
    h = 2 * round(w * info["render"]["height"] / info["render"]["width"] / 2)
    font = ImageFont.truetype(font_manager.findfont("DejaVu Sans:bold"), max(12, h // 22))
    program = ffmpeg()
    pipe = subprocess.Popen([program, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{columns * w}x{rows * h}", "-r", str(fps), "-i", "-",
                             *_encoder(program), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(target)], stdin=subprocess.PIPE)
    for i in range(int(np.ceil(n + max(c["delay"] for c in cameras) * fps))):
        out = Image.new("RGB", (columns * w, rows * h), "#0e131a")
        d = ImageDraw.Draw(out)
        for k, c in enumerate(cameras):
            x, y, own = k % columns * w, k // columns * h, round(i - c["delay"] * fps)
            if 0 <= own < n:
                out.paste(Image.open(folder / "frames" / c["name"] / f"{own:05d}.jpg").resize((w, h), Image.LANCZOS), (x, y))
            text = c["name"] + (f"  +{c['delay']:.2f} s" if c["delay"] else "")
            d.rounded_rectangle((x + 10, y + 10, x + 26 + d.textlength(text, font=font), y + 22 + h // 22), 6, fill=INK)
            d.text((x + 18, y + 16 + h // 44), text, font=font, fill="white", anchor="lm")
        pipe.stdin.write(out.tobytes())
    pipe.stdin.close()
    if pipe.wait():
        raise RuntimeError("the video of all the cameras could not be written")
