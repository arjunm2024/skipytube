"""Clicks on the iPhone through an ESP32 that acts as a Bluetooth mouse.

iOS has no "move pointer to x, y" for mice, only relative movement. So every
click goes: push the pointer into a corner (a known position), move a
calibrated number of counts, click.

Calibration maps camera pixels to mouse counts. It is measured once: the
pointer goes to 4 known spots (the home corner, sideways, up/down and
diagonally), and the user clicks where each one landed in the camera view.
Those 4 pairs give a perspective transform (homography):

    counts ~ H @ [camera_x, camera_y, 1]      (H is 3x3)

A homography, unlike a plain scale-and-rotate, stays accurate when the
camera looks at the screen from an angle rather than straight on.
"""
import glob
import logging
import threading
import time

import numpy as np

log = logging.getLogger(__name__)

PORT_PATTERNS = [
    "/dev/ttyUSB*", "/dev/ttyACM*",  # Raspberry Pi / Linux
    "/dev/cu.usbserial*", "/dev/cu.SLAB_USBtoUART*", "/dev/cu.wchusbserial*", "/dev/cu.usbmodem*",  # Mac
]


CALIB_POINTS = ("home", "x", "y", "xy")  # corner, sideways, up/down, diagonal
MIN_TRIANGLE_PX2 = 200.0  # any 3 calibration clicks must span at least this area (px²)


class MouseError(RuntimeError):
    pass


class MouseClicker:
    def __init__(self, cfg, dry_run=False, opener=None):
        self.cfg = cfg  # the live "mouse" section of the config
        self.dry_run = dry_run
        self._opener = opener or self._open_serial
        self._ser = None
        self._lock = threading.RLock()
        self._status = ("unknown", 0.0)

    # --- serial link -----------------------------------------------------
    def _open_serial(self):
        import serial

        port = self.cfg.get("port", "auto")
        if port == "auto":
            ports = sorted(p for pat in PORT_PATTERNS for p in glob.glob(pat))
            if not ports:
                raise MouseError("ESP32 not found on USB")
            port = ports[0]
        ser = serial.Serial(port, 115200, timeout=0.2)
        time.sleep(2)  # most ESP32 boards reset when the port opens
        ser.reset_input_buffer()
        log.info("ESP32 on %s", port)
        return ser

    def _send(self, line, timeout):
        self._ser.write((line + "\n").encode())
        deadline = time.time() + timeout
        while time.time() < deadline:
            reply = self._ser.readline().decode(errors="ignore").strip()
            if reply.startswith("ok"):
                return reply
            if reply.startswith("err"):
                raise MouseError(reply[3:].strip() or "ESP32 error")
        raise MouseError(f"ESP32 didn't answer {line!r}")

    def _cmd(self, line, timeout=10):
        if self.dry_run:
            log.info("mouse: %s", line)
            return "ok connected"
        with self._lock:
            try:
                if self._ser is None:
                    self._ser = self._opener()
                    self._send(f"S {int(self.cfg['step'])} {int(self.cfg['step_delay_ms'])}", 5)
                return self._send(line, timeout)
            except MouseError:
                raise
            except Exception as exc:  # unplugged, permission denied, ...
                self.close()
                raise MouseError(f"USB link to ESP32 failed: {exc}") from exc

    def close(self):
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def status(self):
        """'connected', 'phone not paired', or an error. Cached for 3 s."""
        text, when = self._status
        if time.time() - when < 3 or not self._lock.acquire(blocking=False):
            return text
        try:
            reply = self._cmd("P", timeout=3)
            text = "connected" if reply == "ok connected" else "phone not paired"
        except MouseError as exc:
            text = str(exc)
        finally:
            self._lock.release()
        self._status = (text, time.time())
        return text

    def apply_speed(self):
        if self._ser is not None or self.dry_run:
            self._cmd(f"S {int(self.cfg['step'])} {int(self.cfg['step_delay_ms'])}")

    # --- movement --------------------------------------------------------
    def home(self):
        sx, sy = self.cfg["home_corner"]
        self._cmd(f"H {sx} {sy}")

    def move(self, dx, dy):
        dx, dy = int(round(dx)), int(round(dy))
        # Generous timeout: long moves at a steady speed take a few seconds.
        speed = self.cfg["step"] / (self.cfg["step_delay_ms"] / 1000)
        self._cmd(f"G {dx} {dy}", timeout=5 + (abs(dx) + abs(dy)) / speed * 1.5)

    def click(self):
        self._cmd("C")

    # --- calibration -----------------------------------------------------
    def _calib_settings(self):
        # Calibration is only valid for the corner, distance and speed it was
        # measured with (iOS pointer acceleration depends on speed).
        return {
            "corner": list(self.cfg["home_corner"]),
            "counts": self.cfg["calib_counts"],
            "speed": [self.cfg["step"], self.cfg["step_delay_ms"]],
        }

    def calibrated(self):
        cal = self.cfg.get("calibration") or {}
        same = all(cal.get(k) == v for k, v in self._calib_settings().items())
        return same and all(k in cal for k in CALIB_POINTS)

    def _calib_offsets(self, counts=None, corner=None):
        n = self.cfg["calib_counts"] if counts is None else counts
        sx, sy = self.cfg["home_corner"] if corner is None else corner
        # Move away from the home corner, into the screen.
        ax, ay = -sx * n, -sy * n
        return {"home": (0, 0), "x": (ax, 0), "y": (0, ay), "xy": (ax, ay)}

    def calib_move(self, which):
        """Put the pointer at calibration point `which` (home, x, y or xy)."""
        dx, dy = self._calib_offsets()[which]
        with self._lock:
            self.home()
            if dx or dy:
                self.move(dx, dy)

    def calib_set(self, which, cam_xy):
        """Record where calibration point `which` appeared in the camera view."""
        if which not in CALIB_POINTS:
            raise ValueError(f"Unknown calibration point {which!r}")
        cal = self.cfg.get("calibration") or {}
        settings = self._calib_settings()
        if any(cal.get(k) != v for k, v in settings.items()):
            cal = dict(settings)  # settings changed since earlier points: start over
        cal[which] = [float(cam_xy[0]), float(cam_xy[1])]
        self.cfg["calibration"] = cal

    def _homography(self):
        """3x3 matrix taking camera pixels to mouse counts (from the 4 points)."""
        cal = self.cfg["calibration"]
        offsets = self._calib_offsets(cal["counts"], cal["corner"])
        rows, rhs = [], []
        for name in CALIB_POINTS:
            x, y = cal[name]
            u, v = offsets[name]
            rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
            rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
            rhs += [u, v]
        # Three of the four clicks on one line (or two on the same spot) can't
        # define a perspective: refuse instead of producing wild moves.
        pts = [np.array(cal[name], dtype=float) for name in CALIB_POINTS]
        for i, j, k in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)):
            u, v = pts[j] - pts[i], pts[k] - pts[i]
            if abs(u[0] * v[1] - u[1] * v[0]) / 2 < MIN_TRIANGLE_PX2:
                raise MouseError("Calibration points are too close together or in a line. Redo calibration")
        try:
            h = np.linalg.solve(np.array(rows, dtype=float), np.array(rhs, dtype=float))
        except np.linalg.LinAlgError as exc:
            raise MouseError("Calibration can't be solved. Redo calibration") from exc
        return np.append(h, 1.0).reshape(3, 3)

    def counts_for(self, cam_xy):
        """Mouse counts from the home corner to reach a camera-view point."""
        if not self.calibrated():
            raise MouseError("Not calibrated yet")
        p = self._homography() @ np.array([cam_xy[0], cam_xy[1], 1.0])
        if abs(p[2]) < 1e-9:
            raise MouseError("Point is outside what the calibration covers")
        return float(p[0] / p[2]), float(p[1] / p[2])

    def point_at(self, cam_xy, click=False):
        dx, dy = self.counts_for(cam_xy)
        with self._lock:
            self.home()
            self.move(dx, dy)
            if click:
                self.click()
        return dx, dy
