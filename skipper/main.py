"""SkipyTube: watch the phone screen and click "Skip" wherever it appears.

The camera finds the Skip button anywhere on screen. An ESP32 paired to the
iPhone as a Bluetooth mouse moves the pointer there and clicks.

Run on the Pi:   python3 -m skipper.main
Then open        http://<pi-hostname>.local:8080  to set it up.
"""
import argparse
import copy
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2

from .camera import Camera
from .clicker import MouseClicker, MouseError
from .detector import SkipDetector, prepare

log = logging.getLogger("skipper")
HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
TEMPLATE_DIR = HERE / "templates"
CAPTURE_DIR = HERE / "captures"

DEFAULTS = {
    # lens_position: None = autofocus once at start (Camera Module 3), or a fixed
    # focus in dioptres (1 / metres, e.g. 7.5 for 13 cm). Ignored by fixed-focus cameras.
    "camera": {"source": "auto", "width": 960, "height": 540, "rotate": 0, "lens_position": None},
    "detector": {
        "threshold": 0.70,
        "scales": [0.9, 1.0, 1.1],
        "confirm_frames": 2,
        "area": None,  # [x, y, w, h]: only search here (the phone screen)
    },
    "mouse": {
        "port": "auto",
        # Corner of the PHONE screen the pointer is pushed into before each move,
        # as mouse directions: [-1, -1] = up-left, [1, 1] = down-right.
        "home_corner": [-1, -1],
        "step": 12,  # mouse counts per report...
        "step_delay_ms": 15,  # ...every this many ms (steady speed = repeatable moves)
        "calib_counts": 400,  # how far to move for the calibration points
        "calibration": None,
    },
    "cooldown_s": 4.0,
    "web_port": 8080,
}


def _merge(base, override):
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path=None):
    path = path or CONFIG_PATH
    if path.exists():
        return _merge(DEFAULTS, json.loads(path.read_text()))
    return copy.deepcopy(DEFAULTS)


def save_config(cfg, path=None):
    (path or CONFIG_PATH).write_text(json.dumps(cfg, indent=2))


def _center(box):
    x, y, w, h = box
    return (x + w / 2, y + h / 2)


class Skipper:
    def __init__(self, cfg, dry_run=False, camera=None, clicker=None, config_path=None,
                 template_dir=None, capture_dir=None):
        self.cfg = cfg
        self.config_path = config_path or CONFIG_PATH
        self.capture_dir = Path(capture_dir or CAPTURE_DIR)
        d = cfg["detector"]
        self.camera = camera or Camera(cfg["camera"])
        self.detector = SkipDetector(template_dir or TEMPLATE_DIR, d["threshold"], d["scales"])
        self.clicker = clicker or MouseClicker(cfg["mouse"], dry_run=dry_run)
        self.enabled = True
        self.frozen = False
        self.raw = None  # latest (or frozen) camera frame
        self.jpeg = None  # latest annotated frame for the web view
        self.score = 0.0
        self.hits = 0
        self.clicks = 0
        self.last_click = 0.0
        self.last_error = ""
        self.refocus_requested = False
        self.focus_msg = ""
        self.lock = threading.Lock()
        self.running = True
        self.capture_dir.mkdir(parents=True, exist_ok=True)

    def save(self):
        save_config(self.cfg, self.config_path)

    # --- main loop -------------------------------------------------------
    def loop(self):
        while self.running:
            if self.refocus_requested:  # done here, between frames, not from the web thread
                self.do_refocus()
            if self.frozen:
                time.sleep(0.1)
                continue
            frame = self.camera.read()
            if frame is None:
                time.sleep(0.1)
                continue
            try:
                self.step(frame)
            except Exception:  # keep running; a bad frame shouldn't stop the device
                log.exception("Error processing frame")
                time.sleep(0.5)

    def step(self, frame):
        """Process one camera frame. Returns the camera point clicked, or None."""
        score, box = self.detector.detect(prepare(frame), self.cfg["detector"]["area"])
        match = self.detector.is_match(score)
        self.hits = self.hits + 1 if match else 0
        with self.lock:
            self.raw = frame
            self.score = score
            self.jpeg = self._annotate(frame, score, box, match)

        if (self.enabled and box is not None
                and self.hits >= self.cfg["detector"]["confirm_frames"]
                and self.clicker.calibrated()
                and time.time() - self.last_click > self.cfg["cooldown_s"]):
            target = _center(box)
            self.last_click = time.time()  # also on failure, so errors don't spam
            self.hits = 0
            try:
                self.clicker.point_at(target, click=True)
            except MouseError as exc:
                self.last_error = str(exc)
                log.warning("Click failed: %s", exc)
                return None
            self.last_error = ""
            self.clicks += 1
            self._save_capture(frame, box)
            log.info("Clicked Skip at %s (score %.2f)", [round(v) for v in target], score)
            return target
        return None

    def _annotate(self, frame, score, box, match):
        view = frame.copy()
        area = self.cfg["detector"]["area"]
        if area:
            x, y, w, h = (int(v) for v in area)
            cv2.rectangle(view, (x, y), (x + w, y + h), (255, 200, 0), 1)
        cal = self.cfg["mouse"].get("calibration") or {}
        for key, label in (("home", "H"), ("x", "X"), ("y", "Y"), ("xy", "D")):
            if key in cal:
                px, py = (int(v) for v in cal[key])
                cv2.circle(view, (px, py), 6, (255, 0, 255), 2)
                cv2.putText(view, label, (px + 8, py - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 255), 2)
        if box is not None and score > 0.3:
            x, y, w, h = box
            color = (0, 220, 0) if match else (0, 140, 255)
            cv2.rectangle(view, (x, y), (x + w, y + h), color, 3)
        ok, buf = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return buf.tobytes() if ok else None

    def _save_capture(self, frame, box):
        """Keep the last 20 frames that triggered a click, for troubleshooting."""
        name = time.strftime("click_%Y%m%d_%H%M%S.jpg")
        view = frame.copy()
        x, y, w, h = box
        cv2.rectangle(view, (x, y), (x + w, y + h), (0, 220, 0), 3)
        cv2.imwrite(str(self.capture_dir / name), view)
        for p in sorted(self.capture_dir.glob("click_*.jpg"))[:-20]:
            p.unlink()

    # --- setup actions (called from the web page) ------------------------
    def has_autofocus(self):
        return bool(getattr(self.camera, "has_autofocus", lambda: False)())

    def do_refocus(self):
        try:
            if not self.has_autofocus():
                self.focus_msg = "This camera has a fixed lens"
            elif self.camera.refocus():
                self.focus_msg = "Focused"
            else:
                self.focus_msg = "Autofocus failed: is the phone in view and lit?"
        except Exception as exc:
            log.exception("Refocus failed")
            self.focus_msg = f"Autofocus error: {exc}"
        finally:
            self.refocus_requested = False  # "focusing…" shows until this point

    def _frame(self):
        with self.lock:
            if self.raw is None:
                raise ValueError("No camera frame yet")
            return self.raw.copy()

    def add_template(self, box):
        return self.detector.add_template(self._frame(), box).name

    def clear_templates(self):
        self.detector.clear_templates()

    def set_area(self, box):
        if box is not None:
            fh, fw = self._frame().shape[:2]
            x, y, w, h = (int(v) for v in box)
            x, y = max(0, x), max(0, y)
            box = [x, y, min(w, fw - x), min(h, fh - y)]
            if box[2] < 20 or box[3] < 20:
                raise ValueError("Search area too small")
        self.cfg["detector"]["area"] = box
        self.save()

    def calib_set(self, which, x, y):
        self.clicker.calib_set(which, (x, y))
        self.save()

    def update_settings(self, data):
        if "threshold" in data:
            self.cfg["detector"]["threshold"] = self.detector.threshold = float(data["threshold"])
        if "cooldown_s" in data:
            self.cfg["cooldown_s"] = float(data["cooldown_s"])
        m = self.cfg["mouse"]
        speed_changed = False
        for key in ("step", "step_delay_ms", "calib_counts"):
            if key in data:
                m[key] = int(float(data[key]))
                speed_changed |= key != "calib_counts"
        if "home_corner" in data:
            m["home_corner"] = [int(v) for v in data["home_corner"]]
        if speed_changed:
            self.clicker.apply_speed()
        self.save()

    def status(self):
        m = self.cfg["mouse"]
        return {
            "enabled": self.enabled,
            "frozen": self.frozen,
            "score": round(self.score, 3),
            "match": self.detector.is_match(self.score),
            "clicks": self.clicks,
            "templates": [n for n, _ in self.detector.templates],
            "area": self.cfg["detector"]["area"],
            "mouse": self.clicker.status(),
            "calibrated": self.clicker.calibrated(),
            "calibration": m.get("calibration") or {},
            "last_error": self.last_error,
            "autofocus": self.has_autofocus(),
            "focus": "focusing…" if self.refocus_requested else self.focus_msg,
            "settings": {
                "threshold": self.cfg["detector"]["threshold"],
                "cooldown_s": self.cfg["cooldown_s"],
                "step": m["step"],
                "step_delay_ms": m["step_delay_ms"],
                "calib_counts": m["calib_counts"],
                "home_corner": m["home_corner"],
            },
        }


def make_handler(app):
    page = (HERE / "web.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _json(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            elif self.path == "/status":
                self._json(app.status())
            elif self.path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while app.running:
                        with app.lock:
                            jpg = app.jpeg
                        if jpg:
                            self.wfile.write(
                                b"--frame\r\nContent-Type: image/jpeg\r\n"
                                + f"Content-Length: {len(jpg)}\r\n\r\n".encode()
                                + jpg
                                + b"\r\n"
                            )
                        time.sleep(0.15)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self.send_error(404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            data = json.loads(self.rfile.read(length) or b"{}")
            try:
                if self.path == "/template":
                    self._json({"ok": True, "saved": app.add_template(data["box"])})
                elif self.path == "/clear":
                    app.clear_templates()
                    self._json({"ok": True})
                elif self.path == "/area":
                    app.set_area(data.get("box"))
                    self._json({"ok": True})
                elif self.path == "/calib/move":
                    app.clicker.calib_move(data["which"])
                    self._json({"ok": True})
                elif self.path == "/calib/set":
                    app.calib_set(data["which"], float(data["x"]), float(data["y"]))
                    self._json({"ok": True, "calibrated": app.clicker.calibrated()})
                elif self.path == "/pointer":
                    dx, dy = app.clicker.point_at((float(data["x"]), float(data["y"])),
                                                  click=bool(data.get("click")))
                    self._json({"ok": True, "counts": [round(dx), round(dy)]})
                elif self.path == "/settings":
                    app.update_settings(data)
                    self._json({"ok": True})
                elif self.path == "/refocus":
                    app.refocus_requested = True
                    self._json({"ok": True})
                elif self.path == "/toggle":
                    app.enabled = bool(data.get("enabled", not app.enabled))
                    self._json({"ok": True})
                elif self.path == "/freeze":
                    app.frozen = bool(data.get("frozen", not app.frozen))
                    self._json({"ok": True})
                else:
                    self.send_error(404)
            except (ValueError, KeyError, TypeError, MouseError) as exc:
                self._json({"ok": False, "error": str(exc)}, 400)

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Auto-click YouTube's Skip button")
    parser.add_argument("--dry-run", action="store_true", help="no ESP32: log mouse commands only")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    cfg = load_config()
    app = Skipper(cfg, dry_run=args.dry_run)
    worker = threading.Thread(target=app.loop, daemon=True)
    worker.start()

    port = cfg["web_port"]
    server = ThreadingHTTPServer(("0.0.0.0", port), make_handler(app))
    server.daemon_threads = True
    log.info("Setup page: http://<this-device>:%d", port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.running = False
        worker.join(timeout=2)
        app.camera.close()
        app.clicker.close()


if __name__ == "__main__":
    main()
