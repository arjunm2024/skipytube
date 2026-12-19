"""Camera focus handling, with fake picamera2/libcamera modules (no Pi needed)."""
import copy
import sys
import types

import numpy as np
import pytest

from skipper.camera import Camera
from skipper.main import DEFAULTS, Skipper


class FakePicamera2:
    autofocus = True  # Camera Module 3 has autofocus; set False to act like an OV5647

    def __init__(self):
        self.camera_controls = {"AfMode": (0, 2, 0)} if FakePicamera2.autofocus else {}
        self.controls_set = []
        self.af_cycles = 0

    def create_video_configuration(self, main):
        return main

    def configure(self, cfg):
        pass

    def start(self):
        pass

    def stop(self):
        pass

    def set_controls(self, c):
        self.controls_set.append(c)

    def autofocus_cycle(self):
        self.af_cycles += 1
        return True

    def capture_array(self):
        return np.zeros((540, 960, 3), np.uint8)


@pytest.fixture
def fake_pi(monkeypatch):
    enum = types.SimpleNamespace
    controls = types.SimpleNamespace(
        AfModeEnum=enum(Manual="Manual", Auto="Auto", Continuous="Continuous"),
        AfRangeEnum=enum(Normal="Normal", Macro="Macro", Full="Full"),
    )
    monkeypatch.setitem(sys.modules, "picamera2", types.SimpleNamespace(Picamera2=FakePicamera2))
    monkeypatch.setitem(sys.modules, "libcamera", types.SimpleNamespace(controls=controls))
    FakePicamera2.autofocus = True
    return FakePicamera2


def cam_cfg(**kw):
    return {**DEFAULTS["camera"], "source": "picamera", **kw}


def test_camera_module_3_focuses_once_at_start(fake_pi):
    cam = Camera(cam_cfg())
    assert cam.has_autofocus()
    assert cam._picam.af_cycles == 1
    assert cam._picam.controls_set[-1] == {"AfMode": "Auto", "AfRange": "Full"}


def test_manual_lens_position(fake_pi):
    cam = Camera(cam_cfg(lens_position=7.5))
    assert cam._picam.af_cycles == 0
    assert cam._picam.controls_set[-1] == {"AfMode": "Manual", "LensPosition": 7.5}


def test_fixed_focus_camera_skips_focus(fake_pi):
    fake_pi.autofocus = False  # e.g. OV5647
    cam = Camera(cam_cfg())
    assert not cam.has_autofocus()
    assert cam._picam.controls_set == [] and cam._picam.af_cycles == 0
    assert cam.refocus() is False


def test_refocus_button(fake_pi, tmp_path):
    cfg = copy.deepcopy(DEFAULTS)
    cfg["camera"]["source"] = "picamera"
    app = Skipper(cfg, dry_run=True, config_path=tmp_path / "c.json",
                  template_dir=tmp_path / "t", capture_dir=tmp_path / "cap")
    assert app.status()["autofocus"] is True
    app.refocus_requested = True
    assert app.status()["focus"] == "focusing…"
    app.do_refocus()
    assert app.camera._picam.af_cycles == 2  # once at start, once on request
    assert app.status()["focus"] == "Focused"
