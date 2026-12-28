"""Small web server on this computer only. No other package needed."""
from __future__ import annotations

import io
import itertools
import json
import queue
import re
import struct
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from .. import generate, params
from .describe import page_settings

FILES = {"review.mp4": "video/mp4", "views.mp4": "video/mp4", "video.mp4": "video/mp4", "angles.mot": "text/plain", "markers.trc": "text/plain", "model.osim": "application/xml",
         "camera.json": "application/json", "events.csv": "text/plain", "settings.yaml": "text/plain", "points.npz": "application/octet-stream"}
ZIPS = {"calibration.zip": "calibration", "videos.zip": "videos"}      # made when asked for
_NAME = re.compile(r"[A-Za-z0-9_-]+")


class Studio:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, dict] = {}
        self.waiting: queue.Queue = queue.Queue()
        self.lock = threading.Lock()
        self.body = None
        threading.Thread(target=self.work, daemon=True).start()

    def preview(self, config: dict, seed: int) -> bytes:
        """One turn of the pedals or two steps: header, faces, then vertices for each picture."""
        from ..body.mhr import MHRBody
        from ..motion import movement
        settings = params.sample(config, seed, 0)
        sport = settings.get("sport", "cycling")
        module, move = movement(sport)
        turn = module.cycle(settings) if sport == "squat" else (60. if sport == "cycling" else 120.) / float(module.settings(settings)["motion"]["cadence"])
        if sport != "cycling":
            settings["motion"] = {**settings.get("motion", {}), "cycle_variability": 0.}        # so that the loop closes
        settings["camera"] = {**settings.get("camera", {}), "fps": 24 / turn}
        settings["motion"] = {**settings.get("motion", {}), "duration": turn}
        with self.lock:
            if self.body is None:
                self.body = MHRBody(generate.mhr_folder(generate.asset_folder()))
            clip = move(self.body, settings, seed * 100003)
        v = clip["vertices"].astype(np.float32)
        bike = {} if sport != "cycling" else {"saddle": clip["saddle"].tolist(), "hands": clip["knuckles"].tolist(), "bottom_bracket": module.BB_HEIGHT,
                                              "crank": clip["settings"]["bike"]["crank_length"], "crank_angle": clip["crank_angle"].tolist()}
        head = json.dumps({"sport": sport, "turn": turn, "frames": len(v), "points": v.shape[1], "faces": len(clip["faces"]), "checks": clip["checks"], "settings": params.sample(config, seed, 0), **bike}).encode()
        head += b" " * (-len(head) % 4)
        return struct.pack("<I", len(head)) + head + clip["faces"].astype("<u4").tobytes() + v.astype("<f4").tobytes()

    def order(self, config: dict, seed: int, count: int, quality: str) -> list[str]:
        if quality not in generate.QUALITY or not 1 <= count <= 500:
            raise ValueError("wrong quality or number of clips")
        names, clips = [], list(itertools.islice(params.batch(config, count, seed), 501))
        if len(clips) > 500:
            raise ValueError("more than 500 clips: use the command line for a batch of this size")
        for c in clips:
            generate.rig.expand(c[2], generate.CAMERA, 0)      # a wrong camera is said now, not in an hour
        for name, i, settings, _ in clips:
            while name in self.jobs or (self.folder / name).exists():
                name += "b"
            self.jobs[name] = {"name": name, "step": "waiting", "share": 0.}
            self.waiting.put((name, settings, seed * 100003 + i, quality))
            names.append(name)
        return names

    def work(self):
        while True:
            name, settings, seed, quality = self.waiting.get()
            job = self.jobs[name]
            try:
                generate.make(settings, self.folder / name, seed, quality, progress=lambda step, share: job.update(step=step, share=round(share, 3)))
            except Exception as error:                          # shown on the page, the next clip goes on
                job.update(step="failed", error=str(error)[-600:])

    def clips(self) -> list[dict]:
        out = {}
        for path in sorted(self.folder.glob("*/clip.json"), key=lambda p: -p.stat().st_mtime):
            if (path.parent / "review.mp4").exists() and self.jobs.get(path.parent.name, {}).get("step", "done") == "done":
                info = json.loads(path.read_text())
                out[path.parent.name] = {"name": path.parent.name, "step": "done", "share": 1., "look": info["look"], "checks": info["checks"],
                                         "landmark_error_mm": info["landmark_error_mm"], "files": [f for f in FILES if (path.parent / f).exists()] + [z for z, part in ZIPS.items() if (path.parent / part).is_dir()]}
        return [j for j in self.jobs.values() if j["name"] not in out] + list(out.values())


def start(name: str) -> dict:
    """Settings shown first. The page moves cameras one by one, so a ring is written out."""
    config = params.load(name)
    if config.get("cameras"):
        plain = params.sample(config, 0, 0)
        config["cameras"] = [{k: c[k] for k in ("name", "azimuth", "distance", "height", "field_of_view", "delay")} for c in generate.rig.expand(plain, generate.CAMERA, 0)]
    return config


def saved(config: dict, seed: int, count: int) -> str:
    """The settings as a file. For one athlete the values drawn are written, so that the file makes this athlete again."""
    import yaml
    if count == 1:
        crossed, config = params.grid(config), params.sample(config, seed, 0)
        for path, values in crossed.items():
            config = params.set_value(config, path, {"each": values})
    command = f"synthlete generate my_settings.yaml --seed {seed}" + (f" -n {count}" if count > 1 else "")
    return f"# Make it again with: {command}\n" + yaml.safe_dump(config, sort_keys=False)


def handler(studio: Studio, port: int, config: str = "cycling"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def answer(self, data: bytes, kind: str, code: int = 200, extra: dict | None = None):
            self.send_response(code)
            for k, v in {"Content-Type": kind, "Content-Length": str(len(data)), "Cache-Control": "no-store", **(extra or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def json(self, value, code=200):
            self.answer(json.dumps(value).encode(), "application/json", code)

        def local(self) -> bool:
            """Refuse requests sent by other web sites."""
            return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            path = self.path.split("?")[0]
            if not self.local():
                return self.json({"error": "local use only"}, 403)
            if path == "/":
                return self.answer((Path(__file__).parent / "page.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/api/settings":
                asked = self.path.partition("?sport=")[2]
                if asked and asked not in params.sports():
                    return self.json({"error": "unknown sport"}, 404)
                shown = start(asked or config)
                return self.json({"groups": page_settings(shown.get("sport", "cycling")), "config": shown, "sports": params.sports(), "chosen": asked or shown.get("sport", "cycling")})
            if path == "/api/clips":
                return self.json(studio.clips())
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "clips" and _NAME.fullmatch(parts[1]) and parts[2] in FILES:
                file = studio.folder / parts[1] / parts[2]
                if file.exists():
                    return self.send_file(file, FILES[parts[2]])
            if len(parts) == 3 and parts[0] == "clips" and _NAME.fullmatch(parts[1]) and parts[2] in ZIPS and (studio.folder / parts[1] / ZIPS[parts[2]]).is_dir():
                data, root = io.BytesIO(), studio.folder / parts[1] / ZIPS[parts[2]]
                with zipfile.ZipFile(data, "w") as z:
                    for file in sorted(f for f in root.rglob("*") if f.is_file()):
                        z.write(file, file.relative_to(root.parent))
                return self.answer(data.getvalue(), "application/zip")
            return self.json({"error": "not found"}, 404)

        def send_file(self, file: Path, kind: str):
            size = file.stat().st_size
            asked = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            first = int(asked[1]) if asked else 0
            last = min(int(asked[2]) if asked and asked[2] else size - 1, size - 1)
            if first > last:
                return self.answer(b"", kind, 416, {"Content-Range": f"bytes */{size}"})
            with file.open("rb") as f:
                f.seek(first)
                data = f.read(last - first + 1)
            self.answer(data, kind, 206 if asked else 200, {"Accept-Ranges": "bytes", **({"Content-Range": f"bytes {first}-{last}/{size}"} if asked else {})})

        def do_POST(self):
            if not self.local() or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                return self.json({"error": "local use only"}, 403)
            try:
                order = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                if self.path == "/api/preview":
                    return self.answer(studio.preview(order["config"], int(order["seed"])), "application/octet-stream")
                if self.path == "/api/generate":
                    return self.json(studio.order(order["config"], int(order["seed"]), int(order["count"]), order["quality"]))
                if self.path == "/api/draw":
                    return self.json(params.sample(order["config"], int(order["seed"]), 0))
                if self.path == "/api/yaml":
                    return self.answer(saved(order["config"], int(order.get("seed", 0)), int(order.get("count", 1))).encode(), "text/plain; charset=utf-8")
            except (ValueError, KeyError, TypeError, RuntimeError, OSError) as error:
                return self.json({"error": str(error)}, 400)
            return self.json({"error": "not found"}, 404)
    return Handler


def run(port: int = 8600, folder="clips", browser: bool = True, config: str = "cycling") -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(Studio(folder), port, config))
    start(config)
    print(f"Synthlete: http://127.0.0.1:{port}   (Ctrl+C to stop)")
    if browser:
        threading.Timer(.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
