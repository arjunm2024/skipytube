"""Tests the Bluetooth-mouse clicking against a simulated ESP32 + iPhone pointer.

The fake phone clamps the pointer at the screen edges like iOS does. The fake
camera sees the screen rotated and scaled, either straight on or from an
angle (perspective: the far side of the screen looks smaller).
"""
import copy

import numpy as np
import pytest

import test_clicker as me
from skipper.clicker import MouseClicker, MouseError
from skipper.main import DEFAULTS, Skipper
from test_detector import BTN, background, draw_skip

SCREEN = (2000, 900)  # phone screen size in mouse counts (landscape)
# Camera views: 3x3 matrices taking pointer counts to camera pixels.
VIEWS = {
    "straight": np.array([[0.52, 0.04, 90.0], [-0.03, 0.55, 70.0], [0, 0, 1]]),
    # Looking from below and to one side: a strong keystone, far beyond the ~4°
    # of the planned camera unit.
    "angled": np.array([[0.52, 0.04, 90.0], [-0.03, 0.55, 70.0], [0.00012, -0.0002, 1]]),
}
CAM = VIEWS["angled"]


@pytest.fixture(params=list(VIEWS))
def view(request, monkeypatch):
    monkeypatch.setattr(me, "CAM", VIEWS[request.param])
    return request.param


def to_cam(p):
    x, y = np.asarray(p, float)
    u, v, w = me.CAM @ [x, y, 1.0]
    return np.array([u / w, v / w])


class FakeESP32:
    """Speaks the firmware's serial protocol and moves a simulated pointer."""

    def __init__(self, connected=True):
        self.connected = connected
        self.pointer = np.array([700.0, 300.0])
        self.clicks = []  # camera-view positions of clicks
        self.replies = []

    def _clamp(self):
        self.pointer = np.clip(self.pointer, [0, 0], [SCREEN[0] - 1, SCREEN[1] - 1])

    def write(self, data):
        op, *args = data.decode().split()
        if op == "P":
            self.replies.append("ok connected" if self.connected else "ok disconnected")
        elif op == "S":
            self.replies.append("ok")
        elif not self.connected:
            self.replies.append("err phone not connected")
        elif op == "H":
            self.pointer += np.array([int(args[0]), int(args[1])]) * 10_000
            self._clamp()
            self.replies.append("ok")
        elif op == "G":
            self.pointer[0] += int(args[0])
            self._clamp()
            self.pointer[1] += int(args[1])
            self._clamp()
            self.replies.append("ok")
        elif op == "C":
            self.clicks.append(to_cam(self.pointer))
            self.replies.append("ok")

    def readline(self):
        return (self.replies.pop(0) + "\n").encode() if self.replies else b""

    def close(self):
        pass


def make_clicker(corner=(-1, -1), esp=None):
    esp = esp or FakeESP32()
    cfg = copy.deepcopy(DEFAULTS["mouse"])
    cfg["home_corner"] = list(corner)
    return MouseClicker(cfg, opener=lambda: esp), esp


def calibrate(clicker, esp):
    """What the user does on the web page: move, then click the pointer."""
    for which in ("home", "x", "y", "xy"):
        clicker.calib_move(which)
        assert not clicker.calibrated() or which == "xy"
        clicker.calib_set(which, to_cam(esp.pointer))
    assert clicker.calibrated()


@pytest.mark.parametrize("corner", [(-1, -1), (1, 1), (1, -1), (-1, 1)])
def test_pointer_lands_on_target(corner, view):
    clicker, esp = make_clicker(corner)
    calibrate(clicker, esp)
    rng = np.random.default_rng(0)
    for _ in range(20):
        target_counts = rng.uniform([50, 50], [SCREEN[0] - 50, SCREEN[1] - 50])
        target_cam = to_cam(target_counts)
        clicker.point_at(target_cam, click=True)
        assert np.allclose(esp.clicks[-1], target_cam, atol=1.0)


def test_angled_view_needs_the_fourth_point():
    """With the camera at an angle, the old 3-point fit would miss; 4 points don't."""
    clicker, esp = make_clicker()
    calibrate(clicker, esp)
    cal = clicker.cfg["calibration"]
    n = cal["counts"]
    h = np.array(cal["home"])
    m = np.column_stack([(np.array(cal["x"]) - h) / n, (np.array(cal["y"]) - h) / n])
    target_counts = np.array([1800.0, 800.0])
    target = to_cam(target_counts)
    old_guess = np.linalg.solve(m, target - h)  # what a 3-point fit would send
    assert np.linalg.norm(to_cam(old_guess) - target) > 20  # misses by > 20 px
    assert np.allclose(clicker.counts_for(target), target_counts, atol=0.5)


def test_points_in_a_line_are_rejected():
    clicker, esp = make_clicker()
    calibrate(clicker, esp)
    cal = clicker.cfg["calibration"]
    cal["xy"] = [(a + b) / 2 for a, b in zip(cal["x"], cal["y"])]  # on the x-y line
    with pytest.raises(MouseError, match="in a line"):
        clicker.point_at((300, 200))


def test_old_three_point_calibration_must_be_redone():
    clicker, esp = make_clicker()
    calibrate(clicker, esp)
    del clicker.cfg["calibration"]["xy"]
    assert not clicker.calibrated()


def test_not_calibrated_refuses_to_click():
    clicker, _ = make_clicker()
    with pytest.raises(MouseError, match="Not calibrated"):
        clicker.point_at((100, 100), click=True)


def test_phone_not_paired():
    clicker, _ = make_clicker(esp=FakeESP32(connected=False))
    assert clicker.status() == "phone not paired"
    with pytest.raises(MouseError, match="phone not connected"):
        clicker.home()


def test_esp32_unplugged():
    def opener():
        raise OSError("No such file or directory: '/dev/ttyUSB0'")

    clicker = MouseClicker(copy.deepcopy(DEFAULTS["mouse"]), opener=opener)
    assert "USB link to ESP32 failed" in clicker.status()


@pytest.mark.parametrize("key,value", [("home_corner", [1, 1]), ("step", 30), ("calib_counts", 800)])
def test_changing_settings_invalidates_calibration(key, value):
    clicker, esp = make_clicker()
    calibrate(clicker, esp)
    clicker.cfg[key] = value
    assert not clicker.calibrated()
    with pytest.raises(MouseError, match="Not calibrated"):
        clicker.point_at((300, 200))
    calibrate(clicker, esp)  # redoing it works with the new settings
    clicker.point_at(to_cam([900, 400]), click=True)
    assert np.allclose(esp.clicks[-1], to_cam([900, 400]), atol=1.0)


def test_skipper_clicks_detected_button(tmp_path):
    clicker, esp = make_clicker()
    calibrate(clicker, esp)
    cfg = copy.deepcopy(DEFAULTS)
    cfg["mouse"] = clicker.cfg
    app = Skipper(cfg, camera=object(), clicker=clicker, config_path=tmp_path / "c.json",
                  template_dir=tmp_path / "t", capture_dir=tmp_path / "cap")
    app.raw = draw_skip(background(1))
    app.add_template(list(BTN))

    # YouTube moved the button: it is found and clicked at its new place.
    dx, dy = -500, -300
    for seed in (5, 6):
        app.step(draw_skip(background(seed), dx, dy))
    center = (BTN[0] + dx + BTN[2] / 2, BTN[1] + dy + BTN[3] / 2)
    assert len(esp.clicks) == 1
    assert np.allclose(esp.clicks[0], center, atol=4)

    # No button: no more clicks.
    for seed in range(10, 20):
        app.step(background(seed))
    assert len(esp.clicks) == 1


def test_skipper_survives_mouse_errors(tmp_path):
    clicker, esp = make_clicker()
    calibrate(clicker, esp)
    esp.connected = False
    cfg = copy.deepcopy(DEFAULTS)
    cfg["mouse"] = clicker.cfg
    app = Skipper(cfg, camera=object(), clicker=clicker, config_path=tmp_path / "c.json",
                  template_dir=tmp_path / "t", capture_dir=tmp_path / "cap")
    app.raw = draw_skip(background(1))
    app.add_template(list(BTN))
    for seed in (5, 6):
        assert app.step(draw_skip(background(seed))) is None
    assert "phone not connected" in app.last_error
