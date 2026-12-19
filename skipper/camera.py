"""Camera access: Raspberry Pi camera (Picamera2) with a USB/webcam fallback.

The fallback lets you try the whole pipeline on a laptop before the Pi arrives.
"""
import logging

import cv2

log = logging.getLogger(__name__)

_ROTATIONS = {
    90: cv2.ROTATE_90_CLOCKWISE,
    180: cv2.ROTATE_180,
    270: cv2.ROTATE_90_COUNTERCLOCKWISE,
}


class Camera:
    def __init__(self, cfg):
        self.width = cfg.get("width", 1280)
        self.height = cfg.get("height", 720)
        self.rotate = cfg.get("rotate", 0)
        source = str(cfg.get("source", "auto"))
        self._picam = None
        self._cap = None

        if source in ("auto", "picamera"):
            try:
                from picamera2 import Picamera2

                cam = Picamera2()
                # "RGB888" in Picamera2 is BGR byte order, which is what OpenCV expects.
                cam.configure(
                    cam.create_video_configuration(
                        main={"size": (self.width, self.height), "format": "RGB888"}
                    )
                )
                cam.start()
                self._picam = cam
                log.info("Using Raspberry Pi camera at %dx%d", self.width, self.height)
                self._setup_focus(cfg.get("lens_position"))
            except Exception as exc:  # ImportError off-Pi, or no camera attached
                if source == "picamera":
                    raise
                log.info("Pi camera not available (%s); falling back to OpenCV", exc)

        if self._picam is None:
            index = 0 if source in ("auto", "picamera") else int(source)
            cap = cv2.VideoCapture(index)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            if not cap.isOpened():
                raise RuntimeError(f"Could not open camera {index}")
            self._cap = cap
            log.info("Using OpenCV camera %d", index)

    # --- focus (Camera Module 3 has autofocus; OV5647 / v2 have a fixed lens) ---
    def has_autofocus(self):
        return self._picam is not None and "AfMode" in self._picam.camera_controls

    def _setup_focus(self, lens_position):
        if not self.has_autofocus():
            return
        if lens_position is not None:
            # Manual focus, in dioptres (1 / distance in metres): 7.5 = about 13 cm.
            from libcamera import controls

            self._picam.set_controls(
                {"AfMode": controls.AfModeEnum.Manual, "LensPosition": float(lens_position)}
            )
            log.info("Manual focus: lens position %.1f", float(lens_position))
        else:
            self.refocus()

    def refocus(self):
        """Focus once on the screen, then hold that focus.

        The phone doesn't move, so one autofocus is better than continuous
        focusing, which can drift while video plays. Returns True on success.
        """
        if not self.has_autofocus():
            return False
        from libcamera import controls

        # "Full" range includes close-ups: the screen is only ~13 cm away.
        self._picam.set_controls(
            {"AfMode": controls.AfModeEnum.Auto, "AfRange": controls.AfRangeEnum.Full}
        )
        ok = bool(self._picam.autofocus_cycle())
        log.info("Autofocus %s", "done" if ok else "failed (check the camera can see the phone)")
        return ok

    def read(self):
        """Return the latest frame as a BGR numpy array, or None."""
        if self._picam is not None:
            frame = self._picam.capture_array()
        else:
            ok, frame = self._cap.read()
            if not ok:
                return None
        if self.rotate in _ROTATIONS:
            frame = cv2.rotate(frame, _ROTATIONS[self.rotate])
        return frame

    def close(self):
        if self._picam is not None:
            self._picam.stop()
        if self._cap is not None:
            self._cap.release()
